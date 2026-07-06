from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import cmp_to_key
from math import ceil
from threading import Thread
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.article import Article
from app.repositories import risk_repository
from app.repositories.risk_repository import RiskCommercialLine
from app.schemas.forecasts import ArticleForecastResponse, ForecastHorizonMode
from app.schemas.risks import (
    ExpiryCalculationStatus,
    RiskLevel,
    RiskArticleResponse,
    RiskCommercialLineResponse,
    RiskEvaluationResponse,
    RiskCoverageStatus,
    RiskExpirySummaryResponse,
    RiskForecastResponse,
    RiskShortageResponse,
    RiskSortBy,
    RiskSortDirection,
    RiskTableItemResponse,
    RiskTraditionalResponse,
)
from app.services import coverage_service, forecast_service, risk_cache_state
from app.services.risk_analysis_service import (
    calculate_commercial_shortage_risk,
    calculate_shortage_risk,
    calculate_traditional_consumption,
    classify_stock_threshold_risk,
    simulate_sequential_commercial_risk,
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


@dataclass(frozen=True)
class RiskCacheEnsureResult:
    status: coverage_service.CoverageStatus
    started: bool
    refreshed: int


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
    if not hasattr(db, "get_bind"):
        return _evaluate_risks_uncached(
            db,
            page=safe_page,
            page_size=safe_page_size,
            search=search,
            sort_by=sort_by,
            sort_dir=sort_dir,
        )

    reference_date = risk_repository.get_data_reference_date(db)
    if reference_date is None:
        return _empty_response(
            page=safe_page,
            page_size=safe_page_size,
            reference_date=None,
        )

    coverage = coverage_service.get_coverage_status(db)
    if not is_forecast_coverage_complete(coverage):
        coverage_service.request_coverage_background_run(db)
        coverage = coverage_service.get_coverage_status(db)
    if not is_forecast_coverage_complete(coverage):
        return _empty_response(
            page=safe_page,
            page_size=safe_page_size,
            reference_date=reference_date,
            coverage=coverage,
        )

    if not coverage.risk_cache_ready:
        ensure_result = ensure_risk_cache(db, run_in_background=False)
        coverage = ensure_result.status
    if not coverage.risk_cache_ready:
        return _empty_response(
            page=safe_page,
            page_size=safe_page_size,
            reference_date=reference_date,
            coverage=coverage,
        )

    article_ids = list(coverage_service.get_valid_forecast_cache_versions(db))
    if risk_repository.normalize_cached_risk_levels(db, article_ids):
        db.commit()
    total = risk_repository.count_cached_risks(
        db,
        article_ids=article_ids,
        search=search,
    )
    pages = ceil(total / safe_page_size) if total else 0
    rows = risk_repository.list_cached_risks(
        db,
        article_ids=article_ids,
        page=safe_page,
        page_size=safe_page_size,
        search=search,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    items = [_risk_table_item_from_row(row) for row in rows]

    return RiskEvaluationResponse(
        reference_date=reference_date,
        page=safe_page,
        page_size=safe_page_size,
        total=total,
        pages=pages,
        items=items,
        cache_hits=len(items),
        forecasts_generated=0,
        skipped=0,
        errors_count=0,
        **_coverage_response_fields(coverage),
    )


def is_forecast_coverage_complete(
    coverage: coverage_service.CoverageStatus,
) -> bool:
    return (
        coverage.has_articles
        and coverage.has_consumptions
        and coverage.forecastable_articles > 0
        and coverage.cached_articles >= coverage.forecastable_articles
        and coverage.coverage_percent >= 100
    )


def ensure_risk_cache(
    db: Session,
    *,
    run_in_background: bool,
) -> RiskCacheEnsureResult:
    coverage = coverage_service.get_coverage_status(db)
    if not is_forecast_coverage_complete(coverage) or coverage.risk_cache_ready:
        return RiskCacheEnsureResult(
            status=coverage,
            started=False,
            refreshed=0,
        )

    if not risk_cache_state.acquire(blocking=False):
        return RiskCacheEnsureResult(
            status=coverage_service.get_coverage_status(db),
            started=False,
            refreshed=0,
        )

    risk_cache_state.clear_error()
    if run_in_background:
        try:
            session_factory = sessionmaker(bind=db.get_bind())
            thread = Thread(
                target=_refresh_risk_cache_locked,
                kwargs={"session_factory": session_factory},
                name="pharmaflow-risk-cache-runner",
                daemon=True,
            )
            thread.start()
            return RiskCacheEnsureResult(
                status=coverage_service.get_coverage_status(db),
                started=True,
                refreshed=0,
            )
        except Exception as exc:
            risk_cache_state.set_error(str(exc))
            risk_cache_state.release()
            raise

    refreshed = _refresh_risk_cache_locked(
        session_factory=lambda: db,
        close_session=False,
    )
    return RiskCacheEnsureResult(
        status=coverage_service.get_coverage_status(db),
        started=True,
        refreshed=refreshed,
    )


def _refresh_risk_cache_locked(
    *,
    session_factory: Callable[[], Session],
    close_session: bool = True,
) -> int:
    session = session_factory()
    try:
        try:
            refreshed = refresh_missing_risk_cache(session)
            risk_cache_state.clear_error()
            return refreshed
        except Exception as exc:
            if hasattr(session, "rollback"):
                session.rollback()
            risk_cache_state.set_error(str(exc))
            logger.exception("Risk cache preparation failed.")
            return 0
    finally:
        if close_session and hasattr(session, "close"):
            session.close()
        risk_cache_state.release()


def _evaluate_risks_uncached(
    db: Session,
    *,
    page: int,
    page_size: int,
    search: str | None = None,
    sort_by: RiskSortBy | None = None,
    sort_dir: RiskSortDirection = "asc",
) -> RiskEvaluationResponse:
    reference_date = risk_repository.get_data_reference_date(db)
    if reference_date is None:
        return _empty_response(
            page=page,
            page_size=page_size,
            reference_date=None,
        )

    total = risk_repository.count_family_900_article_candidates(
        db,
        search=search,
    )
    pages = ceil(total / page_size) if total else 0
    if sort_by is None:
        articles = risk_repository.list_family_900_article_candidates(
            db,
            page=page,
            page_size=page_size,
            search=search,
        )
    else:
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
        offset = (page - 1) * page_size
        items = items[offset:offset + page_size]

    return RiskEvaluationResponse(
        reference_date=reference_date,
        page=page,
        page_size=page_size,
        total=total,
        pages=pages,
        items=items,
        cache_hits=batch.cache_hits,
        forecasts_generated=batch.forecasts_generated,
        skipped=batch.skipped,
        errors_count=batch.errors_count,
        coverage_status="complete",
        coverage_percent=100 if total else 0,
        forecastable_articles=total,
        cached_articles=total,
        risk_cached_articles=total,
        risk_cache_ready=True,
        risk_cache_count=total,
        risk_cache_status="ready",
        results_ready=True,
        message="Mode calcul isolé.",
    )


def refresh_missing_risk_cache(db: Session) -> int:
    reference_date = risk_repository.get_data_reference_date(db)
    if reference_date is None:
        return 0

    expected_versions = coverage_service.get_valid_forecast_cache_versions(db)
    if not expected_versions:
        return 0

    normalized = risk_repository.normalize_cached_risk_levels(
        db,
        list(expected_versions),
    )
    cached_versions = risk_repository.get_cached_risk_versions(
        db,
        list(expected_versions),
    )
    line_complete_ids = risk_repository.get_cached_risk_line_complete_article_ids(
        db,
        list(expected_versions),
    )
    stale_article_ids = [
        article_id
        for article_id, expected_version in expected_versions.items()
        if (
            cached_versions.get(article_id) != expected_version
            or article_id not in line_complete_ids
        )
    ]
    if not stale_article_ids:
        if normalized:
            db.commit()
        return 0

    states_by_id = {
        state.article_id: state
        for state in coverage_service.get_forecastable_states(db)
    }
    articles = list(
        db.scalars(
            select(Article)
            .where(Article.id_article.in_(stale_article_ids))
            .order_by(Article.id_article.asc())
        )
    )
    batch = _evaluate_articles(
        db,
        articles=articles,
        reference_date=reference_date,
    )
    saved = 0
    for item in batch.items:
        state = states_by_id.get(item.article_id)
        if state is None:
            continue
        risk_repository.upsert_cached_risk(
            db,
            item=item,
            famille_code=state.famille_code,
            reference_date=reference_date,
            coverage_version=expected_versions[item.article_id],
        )
        saved += 1
    risk_repository.delete_cached_risks_except(
        db,
        article_ids=list(expected_versions),
    )
    db.commit()
    return saved + normalized


def _risk_table_item_from_row(row: object) -> RiskTableItemResponse:
    commercial_lines = [
        _risk_commercial_line_from_cache(line)
        for line in getattr(row, "commercial_lines", [])
    ]
    return RiskTableItemResponse(
        article_id=int(getattr(row, "id_article")),
        nomenclature=getattr(row, "nomenclature"),
        famille_code=int(getattr(row, "famille_code")),
        stock_total=getattr(row, "stock_total"),
        prevision_qte=getattr(row, "prevision_qte"),
        manque_qte=getattr(row, "manque_qte"),
        commercial_lines_count=len(commercial_lines),
        nearest_expiry_date=getattr(row, "nearest_expiry_date"),
        risk_expiration_percentage=getattr(row, "risk_expiration_percentage"),
        shortage_level=getattr(row, "shortage_level"),
        shortage_rank=int(getattr(row, "shortage_rank")),
        safety_stock=getattr(row, "safety_stock"),
        reorder_point=getattr(row, "reorder_point"),
        stock_min_trad=getattr(row, "stock_min_trad"),
        stock_max_trad=getattr(row, "stock_max_trad"),
        point_cmd_trad=getattr(row, "point_cmd_trad"),
        reference_date=getattr(row, "reference_date"),
        coverage_version=getattr(row, "coverage_version"),
        computed_at=getattr(row, "computed_at"),
        commercial_lines=commercial_lines,
    )


def _risk_commercial_line_from_cache(row: object) -> RiskCommercialLineResponse:
    shortage_level = getattr(row, "shortage_level")
    return RiskCommercialLineResponse(
        idarticulo=int(getattr(row, "idarticulo") or 0),
        articulo=getattr(row, "nom_commercial") or "",
        lot=getattr(row, "lot"),
        depot_label=getattr(row, "depot_label"),
        stock_initial=getattr(row, "stock"),
        expiry_date=getattr(row, "expiry_date"),
        remaining_at_expiry=getattr(row, "remaining_at_expiry"),
        prevision_qte=getattr(row, "prevision_qte"),
        demand_until_expiry_qte=getattr(row, "demand_until_expiry_qte"),
        interval_forecast_qte=getattr(row, "interval_forecast_qte"),
        incoming_deficit_qte=getattr(row, "incoming_deficit_qte"),
        effective_stock_qte=getattr(row, "effective_stock_qte"),
        balance_qte=getattr(row, "balance_qte"),
        manque_qte=getattr(row, "manque_qte"),
        rupture_level=_english_shortage_level(shortage_level),
        shortage_level=shortage_level,
        shortage_rank=int(getattr(row, "shortage_rank")),
        expiry_risk_score=getattr(row, "expiry_risk_score"),
        expiry_risk_percent=getattr(row, "risk_expiration_percentage"),
        calculation_status=getattr(row, "calculation_status"),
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
            commercial_lines = commercials_by_article.get(article.id_article, [])
            horizon_mode: ForecastHorizonMode = (
                "expiry_date"
                if any(line.date_peremption is not None for line in commercial_lines)
                else "next_year"
            )
            forecast = forecast_service.forecast_article(
                db,
                article.id_article,
                horizon_mode=horizon_mode,
            )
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
        if sort_by == "manque_qte":
            return item.manque_qte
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
    forecast_end = max(
        (point.week_end for point in clipped_forecast),
        default=None,
    )
    commercial_by_id = {
        line.idarticulo: line for line in commercial_lines
    }

    if len(commercial_lines) > 1:
        sequential = simulate_sequential_commercial_risk(
            reference_date=reference_date,
            commercial_lines=commercial_lines,
            forecast_weekly=clipped_forecast,
        )
        child_responses = [
            RiskCommercialLineResponse(
                idarticulo=int(line.line_id),
                articulo=commercial_by_id[int(line.line_id)].articulo,
                lot=commercial_by_id[int(line.line_id)].lot,
                depot_label=commercial_by_id[int(line.line_id)].depot_label,
                stock_initial=line.stock_initial,
                expiry_date=line.expiry_date,
                remaining_at_expiry=(
                    max(line.balance_qte, Decimal("0"))
                    if line.balance_qte is not None
                    else None
                ),
                prevision_qte=line.interval_forecast_qte,
                demand_until_expiry_qte=line.demand_until_expiry_qte,
                interval_forecast_qte=line.interval_forecast_qte,
                incoming_deficit_qte=line.incoming_deficit_qte,
                effective_stock_qte=line.effective_stock_qte,
                balance_qte=line.balance_qte,
                manque_qte=line.manque_qte,
                rupture_level=line.rupture_level,
                shortage_level=_french_shortage_level(line.rupture_level),
                shortage_rank=_shortage_rank(line.rupture_level),
                expiry_risk_score=(
                    line.balance_percent / Decimal("100")
                    if line.balance_percent is not None
                    else None
                ),
                expiry_risk_percent=line.balance_percent,
                calculation_status=line.calculation_status,
            )
            for line in sequential.lines
        ]
        calculable_previsions = [
            line.interval_forecast_qte
            for line in sequential.lines
            if line.interval_forecast_qte is not None
        ]
        prevision_qte = (
            sum(calculable_previsions, Decimal("0"))
            if calculable_previsions
            else None
        )
        nearest_expiry_date = min(
            (
                line.expiry_date
                for line in sequential.lines
                if line.expiry_date is not None
            ),
            default=None,
        )
        parent_shortage_level = (
            sequential.parent_rupture_level or shortage.risk_level
        )
        manque_qte = sequential.final_deficit_qte
        parent_percent = sequential.parent_percent
        parent_score = (
            parent_percent / Decimal("100")
            if parent_percent is not None
            else None
        )
        calculation_status = _sequential_calculation_status(
            child_responses
        )
    else:
        one_line_shortage_level = (
            classify_stock_threshold_risk(
                stock_total=stock_total,
                stock_securite=forecast.stock_securite,
                point_cmd=forecast.point_cmd,
            )
            if len(commercial_lines) == 1
            else shortage.risk_level
        )
        fefo = simulate_fefo_expiry(
            reference_date=reference_date,
            commercial_lines=commercial_lines,
            forecast_weekly=clipped_forecast,
            fallback_average_daily_demand=(
                None
                if forecast.horizon_mode == "expiry_date"
                else _historical_average_daily_demand(
                    traditional.stock_min_trad,
                    reference_date=reference_date,
                )
            ),
        )
        expiry_summary = summarize_article_expiry(fefo.lines)
        child_responses = []
        for line in fefo.lines:
            commercial_shortage = calculate_commercial_shortage_risk(
                reference_date=reference_date,
                stock_line=line.stock_initial,
                line_expiry_date=line.expiry_date,
                forecast_weekly=clipped_forecast,
            )
            demand_until_expiry = (
                commercial_shortage.demand_until_expiry_qte
            )
            line_balance = (
                line.stock_initial - demand_until_expiry
                if demand_until_expiry is not None
                else None
            )
            line_manque = (
                max(-line_balance, Decimal("0"))
                if line_balance is not None
                else None
            )
            remaining_stock = (
                max(line_balance, Decimal("0"))
                if line_balance is not None
                else None
            )
            expiry_percent = (
                (
                    remaining_stock
                    / line.stock_initial
                    * Decimal("100")
                )
                if remaining_stock is not None and line.stock_initial > 0
                else (
                    Decimal("0.000")
                    if remaining_stock is not None
                    else None
                    )
            )
            line_rupture_level = (
                one_line_shortage_level
                if demand_until_expiry is not None
                else None
            )
            child_responses.append(
                RiskCommercialLineResponse(
                    idarticulo=int(line.line_id),
                    articulo=commercial_by_id[int(line.line_id)].articulo,
                    lot=line.lot,
                    depot_label=line.depot_label,
                    stock_initial=line.stock_initial,
                    expiry_date=line.expiry_date,
                    remaining_at_expiry=remaining_stock,
                    prevision_qte=demand_until_expiry,
                    demand_until_expiry_qte=demand_until_expiry,
                    interval_forecast_qte=demand_until_expiry,
                    incoming_deficit_qte=Decimal("0"),
                    effective_stock_qte=line.stock_initial,
                    balance_qte=line_balance,
                    manque_qte=line_manque,
                    rupture_level=line_rupture_level,
                    shortage_level=_french_shortage_level(line_rupture_level),
                    shortage_rank=_shortage_rank(line_rupture_level),
                    expiry_risk_score=(
                        expiry_percent / Decimal("100")
                        if expiry_percent is not None
                        else None
                    ),
                    expiry_risk_percent=expiry_percent,
                    calculation_status=line.calculation_status,
                )
            )
        calculable_previsions = [
            line.prevision_qte
            for line in child_responses
            if line.prevision_qte is not None
        ]
        prevision_qte = (
            sum(calculable_previsions, Decimal("0"))
            if calculable_previsions
            else None
        )
        nearest_expiry_date = expiry_summary.nearest_expiry_date
        parent_shortage_level = one_line_shortage_level
        manque_qte = (
            max(prevision_qte - stock_total, Decimal("0"))
            if prevision_qte is not None
            else None
        )
        parent_percent = max(
            (
                line.expiry_risk_percent
                for line in child_responses
                if line.expiry_risk_percent is not None
            ),
            default=None,
        )
        parent_score = (
            parent_percent / Decimal("100")
            if parent_percent is not None
            else None
        )
        calculation_status = expiry_summary.calculation_status

    return RiskArticleResponse(
        article_id=article.id_article,
        nomenclature=article.nomenclature,
        dci=article.dci,
        stock_total=shortage.stock_total,
        prevision_qte=prevision_qte,
        manque_qte=manque_qte,
        commercial_lines_count=len(commercial_lines),
        nearest_expiry_date=nearest_expiry_date,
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
            level=parent_shortage_level,
            coverage_days=shortage.coverage_days,
            stockout_date=shortage.stockout_date,
            coverage_status=shortage.coverage_status,
            warning=parent_shortage_level != "low",
        ),
        traditional=RiskTraditionalResponse(
            stock_min_trad=traditional.stock_min_trad,
            stock_max_trad=traditional.stock_max_trad,
            point_cmd_trad=traditional.point_cmd_trad,
        ),
        expiry=RiskExpirySummaryResponse(
            worst_score=parent_score,
            worst_percent=parent_percent,
            warning=parent_percent is not None and parent_percent != 0,
            calculation_status=calculation_status,
        ),
        commercial_lines=child_responses,
    )


def _sequential_calculation_status(
    lines: list[RiskCommercialLineResponse],
) -> ExpiryCalculationStatus:
    statuses = {line.calculation_status for line in lines}
    if "forecast" in statuses:
        return "forecast"
    if "beyond_forecast_horizon" in statuses:
        return "beyond_forecast_horizon"
    return "missing_expiry"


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


def _french_shortage_level(value: str | None) -> str | None:
    if value is None:
        return None
    return {
        "high": "Élevé",
        "medium": "Moyen",
        "low": "Faible",
        "Élevé": "Élevé",
        "Moyen": "Moyen",
        "Faible": "Faible",
        "Inconnu": "Inconnu",
    }.get(value, "Inconnu")


def _english_shortage_level(value: str | None) -> RiskLevel | None:
    return {
        "Élevé": "high",
        "Moyen": "medium",
        "Faible": "low",
        "high": "high",
        "medium": "medium",
        "low": "low",
    }.get(value or "")


def _shortage_rank(value: str | None) -> int:
    return {
        "Élevé": 3,
        "Moyen": 2,
        "Faible": 1,
        "high": 3,
        "medium": 2,
        "low": 1,
    }.get(value or "", 0)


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
    coverage: coverage_service.CoverageStatus | None = None,
) -> RiskEvaluationResponse:
    coverage_fields = (
        _coverage_response_fields(coverage)
        if coverage is not None
        else {
            "coverage_status": "none",
            "coverage_percent": 0,
            "forecastable_articles": 0,
            "cached_articles": 0,
            "risk_cached_articles": 0,
            "risk_cache_ready": False,
            "risk_cache_count": 0,
            "risk_cache_status": "empty",
            "risk_cache_error": None,
            "results_ready": False,
            "message": None,
        }
    )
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
        **coverage_fields,
    )


def _coverage_response_fields(
    coverage: coverage_service.CoverageStatus,
) -> dict[str, object]:
    status: RiskCoverageStatus = (
        "complete"
        if coverage.complete
        else "partial"
        if coverage.cached_articles > 0 or coverage.risk_cached_articles > 0
        else "none"
    )
    return {
        "coverage_status": status,
        "coverage_percent": coverage.coverage_percent,
        "forecastable_articles": coverage.forecastable_articles,
        "cached_articles": coverage.cached_articles,
        "risk_cached_articles": coverage.risk_cached_articles,
        "risk_cache_ready": coverage.risk_cache_ready,
        "risk_cache_count": coverage.risk_cache_count,
        "risk_cache_status": coverage.risk_cache_status,
        "risk_cache_error": coverage.risk_cache_error,
        "results_ready": coverage.complete,
        "message": coverage.message,
    }
