from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import cmp_to_key
from math import ceil
from typing import Any

from sqlalchemy.orm import Session

from app.models.article import Article
from app.repositories import risk_repository
from app.repositories.risk_repository import RiskCommercialLine
from app.schemas.forecasts import ArticleForecastResponse
from app.schemas.risks import (
    RiskArticleResponse,
    RiskCommercialLineResponse,
    RiskEvaluationResponse,
    RiskExpirySummaryResponse,
    RiskForecastResponse,
    RiskShortageResponse,
    RiskSortBy,
    RiskSortDirection,
    RiskTraditionalResponse,
)
from app.services import forecast_service
from app.services.risk_analysis_service import (
    calculate_shortage_risk,
    calculate_traditional_consumption,
    simulate_fefo_expiry,
    summarize_article_expiry,
)
from app.utils.logger import get_logger


DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 20

logger = get_logger(__name__)


class RiskPaginationError(ValueError):
    pass


@dataclass(frozen=True)
class _RiskEvaluationBatch:
    items: list[RiskArticleResponse]
    cache_hits: int
    forecasts_generated: int
    skipped: int
    errors_count: int


def evaluate_risks(
    db: Session,
    *,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    search: str | None = None,
    sort_by: RiskSortBy | None = None,
    sort_dir: RiskSortDirection = "asc",
) -> RiskEvaluationResponse:
    safe_page, safe_page_size = _validate_pagination(page, page_size)
    reference_date = risk_repository.get_data_reference_date(db)
    if reference_date is None:
        return _empty_response(
            page=safe_page,
            page_size=safe_page_size,
            reference_date=None,
        )

    total = risk_repository.count_family_900_article_candidates(
        db,
        search=search,
    )
    pages = ceil(total / safe_page_size) if total else 0
    if sort_by is None:
        articles = risk_repository.list_family_900_article_candidates(
            db,
            page=safe_page,
            page_size=safe_page_size,
            search=search,
        )
    else:
        # Calculated risk fields must be sorted before pagination. Evaluating
        # the full filtered set is intentionally limited to sorted requests.
        articles = risk_repository.list_family_900_article_candidates(
            db,
            page=1,
            page_size=max(1, total),
            search=search,
        )
    batch = _evaluate_articles(
        db,
        articles=articles,
        reference_date=reference_date,
    )
    items = batch.items
    if sort_by is not None:
        items = _sort_risk_items(items, sort_by=sort_by, sort_dir=sort_dir)
        offset = (safe_page - 1) * safe_page_size
        items = items[offset:offset + safe_page_size]

    return RiskEvaluationResponse(
        reference_date=reference_date,
        page=safe_page,
        page_size=safe_page_size,
        total=total,
        pages=pages,
        items=items,
        cache_hits=batch.cache_hits,
        forecasts_generated=batch.forecasts_generated,
        skipped=batch.skipped,
        errors_count=batch.errors_count,
    )


def _evaluate_articles(
    db: Session,
    *,
    articles: list[Article],
    reference_date: date,
) -> _RiskEvaluationBatch:
    article_ids = [article.id_article for article in articles]
    commercials_by_article = risk_repository.get_commercial_lines_for_articles(
        db,
        article_ids,
    )
    consumptions_by_article = risk_repository.get_consumptions_for_articles(
        db,
        articles,
        reference_date=reference_date,
    )

    items: list[RiskArticleResponse] = []
    cache_hits = 0
    forecasts_generated = 0
    skipped = 0
    errors_count = 0

    for article in articles:
        try:
            forecast = forecast_service.forecast_article(db, article.id_article)
            commercial_lines = commercials_by_article.get(article.id_article, [])
            consumption_rows = consumptions_by_article.get(article.id_article, [])
            items.append(
                _build_risk_article(
                    article=article,
                    commercial_lines=commercial_lines,
                    consumption_rows=consumption_rows,
                    forecast=forecast,
                    reference_date=reference_date,
                )
            )
            if forecast.from_cache:
                cache_hits += 1
            else:
                forecasts_generated += 1
        except Exception:
            skipped += 1
            errors_count += 1
            logger.exception(
                "Risk evaluation skipped article_id=%s",
                article.id_article,
            )

    return _RiskEvaluationBatch(
        items=items,
        cache_hits=cache_hits,
        forecasts_generated=forecasts_generated,
        skipped=skipped,
        errors_count=errors_count,
    )


def _sort_risk_items(
    items: list[RiskArticleResponse],
    *,
    sort_by: RiskSortBy,
    sort_dir: RiskSortDirection,
) -> list[RiskArticleResponse]:
    severity = {"low": 1, "medium": 2, "high": 3}

    def sort_value(item: RiskArticleResponse) -> Any:
        if sort_by == "stock_securite":
            return item.forecast.stock_securite
        if sort_by == "point_cmd":
            return item.forecast.point_cmd
        if sort_by == "stock_total":
            return item.stock_total
        if sort_by == "prevision_qte":
            return item.prevision_qte
        if sort_by == "nearest_expiry_date":
            return item.nearest_expiry_date
        if sort_by == "shortage_level":
            return severity[item.shortage.level]
        return item.expiry.worst_percent

    def compare(
        left: RiskArticleResponse,
        right: RiskArticleResponse,
    ) -> int:
        left_value = sort_value(left)
        right_value = sort_value(right)

        if left_value is None and right_value is not None:
            return 1
        if left_value is not None and right_value is None:
            return -1
        if left_value is not None and right_value is not None:
            if left_value < right_value:
                return -1 if sort_dir == "asc" else 1
            if left_value > right_value:
                return 1 if sort_dir == "asc" else -1

        if left.article_id < right.article_id:
            return -1
        if left.article_id > right.article_id:
            return 1
        return 0

    return sorted(items, key=cmp_to_key(compare))


def _build_risk_article(
    *,
    article: Article,
    commercial_lines: list[RiskCommercialLine],
    consumption_rows: list[object],
    forecast: ArticleForecastResponse,
    reference_date: date,
) -> RiskArticleResponse:
    clipped_forecast = [
        point
        for point in forecast.forecast_weekly
        if point.week_end > reference_date
    ]
    stock_total = sum(
        (Decimal(str(line.stock or 0)) for line in commercial_lines),
        Decimal("0"),
    )
    shortage = calculate_shortage_risk(
        reference_date=reference_date,
        stock_total=stock_total,
        stock_securite=forecast.stock_securite,
        point_cmd=forecast.point_cmd,
        forecast_weekly=clipped_forecast,
    )
    traditional = calculate_traditional_consumption(
        reference_date=reference_date,
        consumption_rows=consumption_rows,
    )
    fefo = simulate_fefo_expiry(
        reference_date=reference_date,
        commercial_lines=commercial_lines,
        forecast_weekly=clipped_forecast,
        fallback_average_daily_demand=_historical_average_daily_demand(
            traditional.stock_min_trad,
            reference_date=reference_date,
        ),
    )
    expiry_summary = summarize_article_expiry(fefo.lines)
    forecast_end = max(
        (point.week_end for point in clipped_forecast),
        default=None,
    )

    commercial_by_id = {
        line.idarticulo: line for line in commercial_lines
    }
    child_responses = [
        RiskCommercialLineResponse(
            idarticulo=int(line.line_id),
            articulo=commercial_by_id[int(line.line_id)].articulo,
            lot=line.lot,
            depot_label=line.depot_label,
            stock_initial=line.stock_initial,
            expiry_date=line.expiry_date,
            remaining_at_expiry=line.remaining_at_expiry,
            prevision_qte=line.prevision_qte,
            expiry_risk_score=line.expiry_risk_score,
            expiry_risk_percent=line.expiry_risk_percent,
            calculation_status=line.calculation_status,
        )
        for line in fefo.lines
    ]
    calculable_previsions = [
        line.prevision_qte
        for line in fefo.lines
        if line.prevision_qte is not None
    ]
    # Unknown commercial quantities are excluded; the parent is unknown only
    # when no commercial line has a calculable FEFO allocation.
    prevision_qte = (
        sum(calculable_previsions, Decimal("0"))
        if calculable_previsions
        else None
    )

    return RiskArticleResponse(
        article_id=article.id_article,
        nomenclature=article.nomenclature,
        dci=article.dci,
        stock_total=shortage.stock_total,
        prevision_qte=prevision_qte,
        commercial_lines_count=len(commercial_lines),
        nearest_expiry_date=expiry_summary.nearest_expiry_date,
        forecast=RiskForecastResponse(
            status="cached" if forecast.from_cache else "generated",
            model_name=forecast.model_name,
            history_until_week_end=forecast.history_until_week_end,
            forecast_end=forecast_end,
            classe=forecast.classe,
            stock_securite=forecast.stock_securite,
            point_cmd=forecast.point_cmd,
        ),
        shortage=RiskShortageResponse(
            level=shortage.risk_level,
            coverage_days=shortage.coverage_days,
            stockout_date=shortage.stockout_date,
            coverage_status=shortage.coverage_status,
            warning=shortage.shortage_warning,
        ),
        traditional=RiskTraditionalResponse(
            stock_min_trad=traditional.stock_min_trad,
            stock_max_trad=traditional.stock_max_trad,
            point_cmd_trad=traditional.point_cmd_trad,
        ),
        expiry=RiskExpirySummaryResponse(
            worst_score=expiry_summary.worst_expiry_risk_score,
            worst_percent=expiry_summary.worst_expiry_risk_percent,
            warning=expiry_summary.expiry_warning,
            calculation_status=expiry_summary.calculation_status,
        ),
        commercial_lines=child_responses,
    )


def _validate_pagination(page: int, page_size: int) -> tuple[int, int]:
    if page < 1:
        raise RiskPaginationError("La page doit être supérieure ou égale à 1.")
    if page_size < 1:
        raise RiskPaginationError(
            "La taille de page doit être supérieure ou égale à 1."
        )
    return page, min(page_size, MAX_PAGE_SIZE)


def _historical_average_daily_demand(
    trailing_12_month_consumption: Decimal,
    *,
    reference_date: date,
) -> Decimal:
    lower_bound = _subtract_calendar_months(reference_date, 12)
    days = max(1, (reference_date - lower_bound).days)
    return trailing_12_month_consumption / Decimal(days)


def _subtract_calendar_months(value: date, months: int) -> date:
    total_months = (value.year * 12 + value.month - 1) - months
    target_year, zero_based_month = divmod(total_months, 12)
    target_month = zero_based_month + 1
    target_day = min(value.day, monthrange(target_year, target_month)[1])
    return date(target_year, target_month, target_day)


def _empty_response(
    *,
    page: int,
    page_size: int,
    reference_date: date | None,
) -> RiskEvaluationResponse:
    return RiskEvaluationResponse(
        reference_date=reference_date,
        page=page,
        page_size=page_size,
        total=0,
        pages=0,
        items=[],
        cache_hits=0,
        forecasts_generated=0,
        skipped=0,
        errors_count=0,
    )
