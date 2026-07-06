from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy.orm import Session

from app.models import Prevision
from app.repositories import article_repository, dashboard_repository
from app.repositories.dashboard_repository import (
    ArticleValueAggregate,
    DashboardCommercialLine,
    DashboardConsumptionRow,
    DemandState,
)
from app.repositories.risk_repository import RiskCommercialLine
from app.schemas.dashboard import (
    DashboardCharts,
    DashboardConsumption,
    DashboardCoverageGenerationResponse,
    DashboardCoveredSummary,
    DashboardDetailKind,
    DashboardDetailLists,
    DashboardDetailResponse,
    DashboardDetailRow,
    DashboardDistributionPoint,
    DashboardExpiryHorizonDetailItem,
    DashboardExpiryHorizons,
    DashboardExpiryPriorityItem,
    DashboardExpiryRiskCounts,
    DashboardForecasting,
    DashboardInventory,
    DashboardMonthlyConsumptionPoint,
    DashboardOverviewResponse,
    DashboardPriorityItems,
    DashboardRisks,
    DashboardRiskLevelCounts,
    DashboardShortagePriorityItem,
    DashboardStatus,
    DashboardStockByDepotPoint,
    DashboardTopConsumptionValuePoint,
    DashboardTopStockValuePoint,
    RiskCoverage,
)
from app.schemas.forecasts import (
    ArticleForecastResponse,
    ForecastHistoryPoint,
    ForecastParameters,
    ForecastWeeklyPoint,
)
from app.schemas.risks import RiskArticleResponse
from app.services import forecast_service, risk_service
from app.services.demand_analysis_service import (
    MIN_POSITIVE_WEEKS_FOR_FORECAST,
    analyze_demand,
    get_week_bounds,
)


MIN_VALID_CACHE_WEEKS = 52
PRIORITY_LIMIT = 5


class DashboardCoverageGenerationError(RuntimeError):
    pass


def get_dashboard_overview(db: Session) -> DashboardOverviewResponse:
    reference_date = dashboard_repository.get_reference_date(db)
    period_start = (
        _last_calendar_months_start(reference_date, 12)
        if reference_date is not None
        else None
    )
    inventory = dashboard_repository.get_inventory_aggregate(db)
    consumption = dashboard_repository.get_consumption_aggregate(
        db,
        reference_date=reference_date,
        period_start=period_start,
    )
    demand_states = dashboard_repository.list_family_900_demand_states(db)
    forecastable_states = [
        state
        for state in demand_states
        if state.positive_weeks >= MIN_POSITIVE_WEEKS_FOR_FORECAST
    ]
    insufficient_history_articles = sum(
        1
        for state in demand_states
        if state.consumption_count > 0
        and state.positive_weeks < MIN_POSITIVE_WEEKS_FOR_FORECAST
    )
    no_history_articles = sum(
        1 for state in demand_states if state.consumption_count == 0
    )
    article_value_aggregates = dashboard_repository.list_article_value_aggregates(db)
    cache_aggregate = dashboard_repository.get_forecast_cache_aggregate(db)
    previsions = dashboard_repository.list_previsions_for_articles(
        db,
        [state.article_id for state in forecastable_states],
    )
    valid_cache_by_article = _valid_cache_rows_by_article(
        forecastable_states,
        previsions,
    )
    cached_article_ids = sorted(valid_cache_by_article)
    forecastable_articles = len(forecastable_states)
    risk_coverage = _risk_coverage(
        forecastable_articles=forecastable_articles,
        evaluated_articles=len(valid_cache_by_article),
    )
    coverage_is_complete = risk_coverage == "complete"
    consumptions_by_article: dict[int, list[DashboardConsumptionRow]] = {}
    commercials_by_article: dict[int, list[DashboardCommercialLine]] = {}
    risk_items: list[RiskArticleResponse] = []
    if coverage_is_complete:
        consumptions_by_article = dashboard_repository.list_consumptions_for_articles(
            db,
            cached_article_ids,
        )
        commercials_by_article = (
            dashboard_repository.list_commercial_lines_for_articles(
                db,
                cached_article_ids,
            )
        )
        risk_items = _calculate_cached_risks(
            reference_date=reference_date,
            states=forecastable_states,
            cache_by_article=valid_cache_by_article,
            consumptions_by_article=consumptions_by_article,
            commercials_by_article=commercials_by_article,
        )
    shortage_priorities = _build_shortage_priorities(risk_items)
    expiry_priorities = _build_expiry_priorities(
        risk_items,
        commercials_by_article,
    )
    shortage_counts = _count_shortage_levels(risk_items)
    expiry_counts = _count_expiry_levels(risk_items)
    total_missing_qty = sum(
        (
            Decimal(str(item.manque_qte or 0))
            for item in risk_items
        ),
        Decimal("0"),
    )
    evaluated_articles = len(risk_items)
    states_by_id = {state.article_id: state for state in forecastable_states}
    covered_summary = _build_covered_summary(
        cached_article_ids,
        consumptions_by_article,
        commercials_by_article,
    )
    covered_expiry_horizons = _build_covered_expiry_horizons(
        cached_article_ids,
        states_by_id,
        commercials_by_article,
        reference_date=reference_date,
    )
    monthly_consumption = [
        DashboardMonthlyConsumptionPoint(
            month=row.month,
            quantity=row.quantity,
            value=row.value,
        )
        for row in dashboard_repository.list_monthly_consumption_values(
            db,
            reference_date=reference_date,
        )
    ]
    all_article_ids = [aggregate.article_id for aggregate in article_value_aggregates]
    all_commercials_by_article = dashboard_repository.list_commercial_lines_for_articles(
        db,
        all_article_ids,
    )
    depot_distribution = _build_depot_distribution_from_aggregates(
        article_value_aggregates,
        all_commercials_by_article,
    )
    top_stock_value = _build_top_stock_value_from_aggregates(
        article_value_aggregates,
    )
    top_consumption_value = _build_top_consumption_value_from_aggregates(
        article_value_aggregates,
    )
    family_distribution = _build_family_distribution_from_aggregates(
        article_value_aggregates,
    )
    if not coverage_is_complete:
        covered_summary = DashboardCoveredSummary(
            total_articles=0,
            commercial_lines=0,
            stock_quantity=Decimal("0"),
            stock_value=Decimal("0"),
            consumption_quantity=Decimal("0"),
            consumption_value=Decimal("0"),
        )
        covered_expiry_horizons = SimpleNamespace(
            expired_or_due=0,
            less_30_days=0,
            between_30_90_days=0,
            more_90_days=0,
            missing_expiry=0,
        )

    return DashboardOverviewResponse(
        reference_date=reference_date,
        generated_at=datetime.now(timezone.utc),
        status=DashboardStatus(
            risk_coverage=risk_coverage,
            forecast_generation_triggered=False,
        ),
        inventory=DashboardInventory(
            total_articles=inventory.total_articles,
            family_900_articles=inventory.family_900_articles,
            commercial_lines=inventory.commercial_lines,
            unlinked_commercial_lines=inventory.unlinked_commercial_lines,
            stock_total=inventory.stock_total,
            stock_value_total=inventory.stock_value_total,
        ),
        covered=covered_summary,
        consumption=DashboardConsumption(
            total_quantity=consumption.total_quantity,
            last_12_months_quantity=consumption.last_12_months_quantity,
            historical_value=consumption.historical_value,
        ),
        forecasting=DashboardForecasting(
            forecastable_articles=forecastable_articles,
            cached_articles=len(valid_cache_by_article),
            insufficient_history_articles=insufficient_history_articles,
            no_history_articles=no_history_articles,
            forecast_cache_rows=cache_aggregate.forecast_cache_rows,
            latest_forecast_at=cache_aggregate.latest_forecast_at,
        ),
        risks=DashboardRisks(
            evaluated_articles=evaluated_articles,
            unevaluated_articles=max(
                0,
                forecastable_articles - evaluated_articles,
            ),
            shortage=DashboardRiskLevelCounts(**shortage_counts),
            expiry=DashboardExpiryRiskCounts(**expiry_counts),
            total_missing_qty=total_missing_qty,
        ),
        expiry_horizons=DashboardExpiryHorizons(
            expired_or_due=covered_expiry_horizons.expired_or_due,
            less_30_days=covered_expiry_horizons.less_30_days,
            between_30_90_days=covered_expiry_horizons.between_30_90_days,
            more_90_days=covered_expiry_horizons.more_90_days,
            missing_expiry=covered_expiry_horizons.missing_expiry,
        ),
        charts=DashboardCharts(
            monthly_consumption=monthly_consumption,
            families_distribution=family_distribution,
            depots_distribution=depot_distribution,
            top_stock_value=top_stock_value,
            top_consumption_value=top_consumption_value,
            stock_by_depot=[
                DashboardStockByDepotPoint(
                    depot=row.depot,
                    stock_quantity=row.stock_quantity,
                    stock_value=row.stock_value,
                )
                for row in dashboard_repository.list_stock_by_depot(db)
            ],
        ),
        priority_items=DashboardPriorityItems(
            shortage=shortage_priorities,
            expiry=expiry_priorities,
        ),
        detail_lists=DashboardDetailLists(
            shortage_high=[],
            expiry_high=[],
            expired_or_due=[],
            less_30_days=[],
        ),
    )


def generate_next_forecast_cache(
    db: Session,
) -> DashboardCoverageGenerationResponse:
    forecastable_states = [
        state
        for state in dashboard_repository.list_family_900_demand_states(db)
        if state.positive_weeks >= MIN_POSITIVE_WEEKS_FOR_FORECAST
    ]
    valid_cache_by_article = _valid_cache_rows_by_article(
        forecastable_states,
        dashboard_repository.list_previsions_for_articles(
            db,
            [state.article_id for state in forecastable_states],
        ),
    )
    target = next(
        (
            state
            for state in forecastable_states
            if state.article_id not in valid_cache_by_article
        ),
        None,
    )
    if target is None:
        return _coverage_generation_response(
            forecastable_states=forecastable_states,
            cached_count=len(valid_cache_by_article),
            generated=False,
            completed=True,
            message="La couverture prévisionnelle est déjà complète.",
        )

    try:
        forecast = forecast_service.forecast_article(
            db,
            target.article_id,
            horizon_mode="next_year",
        )
    except forecast_service.ForecastEligibilityError as exc:
        raise DashboardCoverageGenerationError(str(exc)) from exc

    refreshed_cache_by_article = _valid_cache_rows_by_article(
        forecastable_states,
        dashboard_repository.list_previsions_for_articles(
            db,
            [state.article_id for state in forecastable_states],
        ),
    )
    cached_count = len(refreshed_cache_by_article)
    completed = cached_count >= len(forecastable_states)
    return _coverage_generation_response(
        forecastable_states=forecastable_states,
        cached_count=cached_count,
        generated=not forecast.from_cache,
        completed=completed,
        generated_article_id=target.article_id,
        generated_article_name=target.nomenclature,
        message=(
            "Couverture prévisionnelle complète."
            if completed
            else f"Prévision générée pour {target.nomenclature}."
        ),
    )


def get_dashboard_detail(
    db: Session,
    kind: DashboardDetailKind,
) -> DashboardDetailResponse:
    reference_date = dashboard_repository.get_reference_date(db)
    demand_states = dashboard_repository.list_family_900_demand_states(db)
    forecastable_states = [
        state
        for state in demand_states
        if state.positive_weeks >= MIN_POSITIVE_WEEKS_FOR_FORECAST
    ]
    valid_cache_by_article = _valid_cache_rows_by_article(
        forecastable_states,
        dashboard_repository.list_previsions_for_articles(
            db,
            [state.article_id for state in forecastable_states],
        ),
    )
    cached_article_ids = sorted(valid_cache_by_article)
    states_by_id = {state.article_id: state for state in forecastable_states}
    consumptions_by_article = dashboard_repository.list_consumptions_for_articles(
        db,
        cached_article_ids,
    )
    commercials_by_article = dashboard_repository.list_commercial_lines_for_articles(
        db,
        cached_article_ids,
    )
    risk_items = _calculate_cached_risks(
        reference_date=reference_date,
        states=forecastable_states,
        cache_by_article=valid_cache_by_article,
        consumptions_by_article=consumptions_by_article,
        commercials_by_article=commercials_by_article,
    )

    if kind.startswith("shortage_"):
        level = kind.removeprefix("shortage_")
        rows = _build_shortage_detail_rows(
            risk_items,
            states_by_id,
            level=level,
        )
    elif kind.startswith("expiry_"):
        rows = _build_expiry_risk_detail_rows(
            risk_items,
            states_by_id,
            commercials_by_article,
            kind=kind,
        )
    else:
        rows = _build_expiry_horizon_detail_rows(
            cached_article_ids,
            states_by_id,
            commercials_by_article,
            reference_date=reference_date,
            kind=kind,
        )

    return DashboardDetailResponse(kind=kind, total=len(rows), items=rows)


def _coverage_generation_response(
    *,
    forecastable_states: list[DemandState],
    cached_count: int,
    generated: bool,
    completed: bool,
    message: str,
    generated_article_id: int | None = None,
    generated_article_name: str | None = None,
) -> DashboardCoverageGenerationResponse:
    total = len(forecastable_states)
    return DashboardCoverageGenerationResponse(
        generated=generated,
        completed=completed,
        cached_articles=cached_count,
        forecastable_articles=total,
        coverage_percent=_coverage_percent(cached_count, total),
        generated_article_id=generated_article_id,
        generated_article_name=generated_article_name,
        message=message,
    )


def _build_shortage_detail_rows(
    risk_items: list[RiskArticleResponse],
    states_by_id: dict[int, DemandState],
    *,
    level: str,
) -> list[DashboardDetailRow]:
    rows: list[DashboardDetailRow] = []
    for item in risk_items:
        if item.shortage.level != level:
            continue
        state = states_by_id.get(item.article_id)
        rows.append(
            DashboardDetailRow(
                article_id=item.article_id,
                nomenclature=item.nomenclature,
                famille_code=state.famille_code if state else None,
                stock_quantity=item.stock_total,
                prevision_qte=item.prevision_qte,
                manque_qte=item.manque_qte,
                expiry_date=item.nearest_expiry_date,
                level=item.shortage.level,
            )
        )
    rows.sort(
        key=lambda row: (
            -(row.manque_qte or Decimal("0")),
            row.expiry_date or date.max,
            row.nomenclature,
        )
    )
    return rows


def _build_expiry_risk_detail_rows(
    risk_items: list[RiskArticleResponse],
    states_by_id: dict[int, DemandState],
    commercials_by_article: dict[int, list[DashboardCommercialLine]],
    *,
    kind: DashboardDetailKind,
) -> list[DashboardDetailRow]:
    rows: list[DashboardDetailRow] = []
    for item in risk_items:
        if _expiry_level_key(item.expiry.worst_percent) != kind:
            continue
        state = states_by_id.get(item.article_id)
        rows.append(
            DashboardDetailRow(
                article_id=item.article_id,
                nomenclature=item.nomenclature,
                famille_code=state.famille_code if state else None,
                stock_quantity=item.stock_total,
                prevision_qte=item.prevision_qte,
                manque_qte=item.manque_qte,
                expiry_date=item.nearest_expiry_date,
                level=kind.removeprefix("expiry_"),
                estimated_value_exposed=_article_expiry_value_exposed(
                    item,
                    commercials_by_article.get(item.article_id, []),
                ),
            )
        )
    rows.sort(
        key=lambda row: (
            -(row.estimated_value_exposed or Decimal("0")),
            row.expiry_date or date.max,
            row.nomenclature,
        )
    )
    return rows


def _build_expiry_horizon_detail_rows(
    article_ids: list[int],
    states_by_id: dict[int, DemandState],
    commercials_by_article: dict[int, list[DashboardCommercialLine]],
    *,
    reference_date: date | None,
    kind: DashboardDetailKind,
) -> list[DashboardDetailRow]:
    thirty_day_date = (
        reference_date + timedelta(days=30)
        if reference_date is not None
        else None
    )
    ninety_day_date = (
        reference_date + timedelta(days=90)
        if reference_date is not None
        else None
    )
    rows: list[DashboardDetailRow] = []
    for article_id in article_ids:
        state = states_by_id.get(article_id)
        for line in commercials_by_article.get(article_id, []):
            category = _expiry_horizon_category(
                line.date_peremption,
                reference_date=reference_date,
                thirty_day_date=thirty_day_date,
                ninety_day_date=ninety_day_date,
            )
            if category != kind:
                continue
            rows.append(
                DashboardDetailRow(
                    article_id=article_id,
                    nomenclature=state.nomenclature if state else "Article non lié",
                    commercial_article=line.articulo,
                    famille_code=state.famille_code if state else None,
                    depot=line.depot_label or str(line.code_depot),
                    stock_quantity=Decimal(str(line.stock)),
                    expiry_date=line.date_peremption,
                    category=category,
                    estimated_value_exposed=Decimal(str(line.stock)) * line.prix,
                )
            )
    rows.sort(
        key=lambda row: (
            row.expiry_date or date.max,
            row.nomenclature,
            row.commercial_article or "",
        )
    )
    return rows


def _expiry_level_key(value: Decimal | None) -> DashboardDetailKind:
    if value is None:
        return "expiry_unknown"
    safe_percent = max(Decimal("0"), Decimal(str(value)))
    if safe_percent > Decimal("70"):
        return "expiry_high"
    if safe_percent > Decimal("30"):
        return "expiry_medium"
    return "expiry_low"


def _article_expiry_value_exposed(
    item: RiskArticleResponse,
    commercial_lines: list[DashboardCommercialLine],
) -> Decimal | None:
    commercials_by_id = {line.idarticulo: line for line in commercial_lines}
    exposed = Decimal("0")
    has_value = False
    for risk_line in item.commercial_lines:
        if risk_line.expiry_risk_percent is None:
            continue
        source = commercials_by_id.get(risk_line.idarticulo)
        if source is None:
            continue
        percent = max(Decimal("0"), Decimal(str(risk_line.expiry_risk_percent)))
        exposed += (
            Decimal(str(risk_line.stock_initial))
            * source.prix
            * percent
            / Decimal("100")
        )
        has_value = True
    return exposed if has_value else None


def _coverage_percent(cached_count: int, total_count: int) -> int:
    if total_count <= 0:
        return 0
    return min(100, round((cached_count / total_count) * 100))


def _build_covered_summary(
    article_ids: list[int],
    consumptions_by_article: dict[int, list[DashboardConsumptionRow]],
    commercials_by_article: dict[int, list[DashboardCommercialLine]],
) -> DashboardCoveredSummary:
    stock_quantity = sum(
        (
            Decimal(str(line.stock))
            for article_id in article_ids
            for line in commercials_by_article.get(article_id, [])
        ),
        Decimal("0"),
    )
    stock_value = sum(
        (
            Decimal(str(line.stock)) * line.prix
            for article_id in article_ids
            for line in commercials_by_article.get(article_id, [])
        ),
        Decimal("0"),
    )
    consumption_quantity = sum(
        (
            _article_consumption_quantity(
                consumptions_by_article.get(article_id, [])
            )
            for article_id in article_ids
        ),
        Decimal("0"),
    )
    consumption_value = sum(
        (
            _article_consumption_quantity(
                consumptions_by_article.get(article_id, [])
            )
            * _article_unit_price(commercials_by_article.get(article_id, []))
            for article_id in article_ids
        ),
        Decimal("0"),
    )
    commercial_lines = sum(
        len(commercials_by_article.get(article_id, []))
        for article_id in article_ids
    )
    return DashboardCoveredSummary(
        total_articles=len(article_ids),
        commercial_lines=commercial_lines,
        stock_quantity=stock_quantity,
        stock_value=stock_value,
        consumption_quantity=consumption_quantity,
        consumption_value=consumption_value,
    )


def _build_covered_expiry_horizons(
    article_ids: list[int],
    states_by_id: dict[int, DemandState],
    commercials_by_article: dict[int, list[DashboardCommercialLine]],
    *,
    reference_date: date | None,
):
    counts = {
        "expired_or_due": 0,
        "less_30_days": 0,
        "between_30_90_days": 0,
        "more_90_days": 0,
        "missing_expiry": 0,
    }
    expired_details: list[DashboardExpiryHorizonDetailItem] = []
    less_30_details: list[DashboardExpiryHorizonDetailItem] = []
    thirty_day_date = (
        reference_date + timedelta(days=30)
        if reference_date is not None
        else None
    )
    ninety_day_date = (
        reference_date + timedelta(days=90)
        if reference_date is not None
        else None
    )
    for article_id in article_ids:
        state = states_by_id.get(article_id)
        for line in commercials_by_article.get(article_id, []):
            category = _expiry_horizon_category(
                line.date_peremption,
                reference_date=reference_date,
                thirty_day_date=thirty_day_date,
                ninety_day_date=ninety_day_date,
            )
            counts[category] += 1
            if category not in {"expired_or_due", "less_30_days"}:
                continue
            detail = DashboardExpiryHorizonDetailItem(
                article_id=article_id,
                nomenclature=state.nomenclature if state else "Article non lié",
                commercial_article=line.articulo,
                stock_quantity=Decimal(str(line.stock)),
                expiry_date=line.date_peremption,
                category=category,
                estimated_value_exposed=Decimal(str(line.stock)) * line.prix,
            )
            if category == "expired_or_due":
                expired_details.append(detail)
            else:
                less_30_details.append(detail)

    expired_details.sort(key=lambda item: (item.expiry_date or date.max, item.nomenclature))
    less_30_details.sort(key=lambda item: (item.expiry_date or date.max, item.nomenclature))
    return SimpleNamespace(
        **counts,
        expired_or_due_details=expired_details,
        less_30_days_details=less_30_details,
    )


def _expiry_horizon_category(
    expiry_date: date | None,
    *,
    reference_date: date | None,
    thirty_day_date: date | None,
    ninety_day_date: date | None,
) -> str:
    if expiry_date is None:
        return "missing_expiry"
    if reference_date is None or thirty_day_date is None or ninety_day_date is None:
        return "more_90_days"
    if expiry_date <= reference_date:
        return "expired_or_due"
    if expiry_date <= thirty_day_date:
        return "less_30_days"
    if expiry_date <= ninety_day_date:
        return "between_30_90_days"
    return "more_90_days"


def _build_monthly_consumption_value(
    article_ids: list[int],
    consumptions_by_article: dict[int, list[DashboardConsumptionRow]],
    commercials_by_article: dict[int, list[DashboardCommercialLine]],
    *,
    reference_date: date | None,
) -> list[DashboardMonthlyConsumptionPoint]:
    rows = [
        row
        for article_id in article_ids
        for row in consumptions_by_article.get(article_id, [])
    ]
    if reference_date is None or not rows:
        return []

    period_start = min(row.date_consommation for row in rows)
    quantity_by_month: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    value_by_month: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for article_id in article_ids:
        unit_price = _article_unit_price(commercials_by_article.get(article_id, []))
        for row in consumptions_by_article.get(article_id, []):
            month = row.date_consommation.strftime("%Y-%m")
            quantity_by_month[month] += Decimal(str(row.qte))
            value_by_month[month] += Decimal(str(row.qte)) * unit_price

    return [
        DashboardMonthlyConsumptionPoint(
            month=month.strftime("%Y-%m"),
            quantity=quantity_by_month[month.strftime("%Y-%m")],
            value=value_by_month[month.strftime("%Y-%m")],
        )
        for month in _calendar_months(period_start, reference_date)
    ]


def _build_top_stock_value_from_aggregates(
    aggregates: list[ArticleValueAggregate],
) -> list[DashboardTopStockValuePoint]:
    rows = [
        DashboardTopStockValuePoint(
            article_id=row.article_id,
            nomenclature=row.nomenclature,
            stock_quantity=row.stock_quantity,
            stock_value=row.stock_value,
        )
        for row in aggregates
    ]
    rows.sort(key=lambda row: (-row.stock_value, row.nomenclature))
    return rows


def _build_top_consumption_value_from_aggregates(
    aggregates: list[ArticleValueAggregate],
) -> list[DashboardTopConsumptionValuePoint]:
    rows = [
        DashboardTopConsumptionValuePoint(
            article_id=row.article_id,
            nomenclature=row.nomenclature,
            consumption_quantity=row.consumption_quantity,
            consumption_value=row.consumption_value,
        )
        for row in aggregates
    ]
    rows.sort(key=lambda row: (-row.consumption_value, row.nomenclature))
    return rows


def _build_family_distribution_from_aggregates(
    aggregates: list[ArticleValueAggregate],
) -> list[DashboardDistributionPoint]:
    buckets: dict[str, dict[str, object]] = {}
    for row in aggregates:
        key = str(row.famille_code)
        bucket = buckets.setdefault(
            key,
            {
                "label": f"{row.famille_code} — {article_repository.get_family_label(row.famille_code)}",
                "article_ids": set(),
                "commercial_lines": 0,
                "stock_quantity": Decimal("0"),
                "stock_value": Decimal("0"),
                "consumption_quantity": Decimal("0"),
                "consumption_value": Decimal("0"),
            },
        )
        bucket["article_ids"].add(row.article_id)  # type: ignore[union-attr]
        bucket["commercial_lines"] = int(bucket["commercial_lines"]) + row.commercial_lines
        bucket["stock_quantity"] = Decimal(str(bucket["stock_quantity"])) + row.stock_quantity
        bucket["stock_value"] = Decimal(str(bucket["stock_value"])) + row.stock_value
        bucket["consumption_quantity"] = Decimal(str(bucket["consumption_quantity"])) + row.consumption_quantity
        bucket["consumption_value"] = Decimal(str(bucket["consumption_value"])) + row.consumption_value
    return _distribution_points_from_buckets(buckets)


def _build_depot_distribution_from_aggregates(
    aggregates: list[ArticleValueAggregate],
    commercials_by_article: dict[int, list[DashboardCommercialLine]],
) -> list[DashboardDistributionPoint]:
    aggregates_by_id = {row.article_id: row for row in aggregates}
    buckets: dict[str, dict[str, object]] = {}
    for article_id, lines in commercials_by_article.items():
        aggregate = aggregates_by_id.get(article_id)
        if aggregate is None:
            continue
        total_line_count = max(1, len(lines))
        for line in lines:
            key = str(line.code_depot)
            label = (
                f"{line.code_depot} — {line.depot_label}"
                if line.depot_label
                else str(line.code_depot)
            )
            bucket = buckets.setdefault(
                key,
                {
                    "label": label,
                    "article_ids": set(),
                    "commercial_lines": 0,
                    "stock_quantity": Decimal("0"),
                    "stock_value": Decimal("0"),
                    "consumption_quantity": Decimal("0"),
                    "consumption_value": Decimal("0"),
                },
            )
            line_stock_value = Decimal(str(line.stock)) * line.prix
            share = (
                line_stock_value / aggregate.stock_value
                if aggregate.stock_value > 0
                else Decimal("1") / Decimal(total_line_count)
            )
            bucket["article_ids"].add(article_id)  # type: ignore[union-attr]
            bucket["commercial_lines"] = int(bucket["commercial_lines"]) + 1
            bucket["stock_quantity"] = Decimal(str(bucket["stock_quantity"])) + Decimal(str(line.stock))
            bucket["stock_value"] = Decimal(str(bucket["stock_value"])) + line_stock_value
            bucket["consumption_quantity"] = Decimal(str(bucket["consumption_quantity"])) + (aggregate.consumption_quantity * share)
            bucket["consumption_value"] = Decimal(str(bucket["consumption_value"])) + (aggregate.consumption_value * share)
    return _distribution_points_from_buckets(buckets)


def _build_top_stock_value(
    states_by_id: dict[int, DemandState],
    article_ids: list[int],
    commercials_by_article: dict[int, list[DashboardCommercialLine]],
) -> list[DashboardTopStockValuePoint]:
    rows = [
        DashboardTopStockValuePoint(
            article_id=article_id,
            nomenclature=states_by_id[article_id].nomenclature,
            stock_quantity=_article_stock_quantity(
                commercials_by_article.get(article_id, [])
            ),
            stock_value=_article_stock_value(
                commercials_by_article.get(article_id, [])
            ),
        )
        for article_id in article_ids
        if article_id in states_by_id
    ]
    rows.sort(key=lambda row: (-row.stock_value, row.nomenclature))
    return rows


def _build_top_consumption_value(
    states_by_id: dict[int, DemandState],
    article_ids: list[int],
    consumptions_by_article: dict[int, list[DashboardConsumptionRow]],
    commercials_by_article: dict[int, list[DashboardCommercialLine]],
) -> list[DashboardTopConsumptionValuePoint]:
    rows = []
    for article_id in article_ids:
        state = states_by_id.get(article_id)
        if state is None:
            continue
        consumption_quantity = _article_consumption_quantity(
            consumptions_by_article.get(article_id, [])
        )
        rows.append(
            DashboardTopConsumptionValuePoint(
                article_id=article_id,
                nomenclature=state.nomenclature,
                consumption_quantity=consumption_quantity,
                consumption_value=consumption_quantity
                * _article_unit_price(commercials_by_article.get(article_id, [])),
            )
        )
    rows.sort(key=lambda row: (-row.consumption_value, row.nomenclature))
    return rows


def _build_family_distribution(
    states_by_id: dict[int, DemandState],
    article_ids: list[int],
    consumptions_by_article: dict[int, list[DashboardConsumptionRow]],
    commercials_by_article: dict[int, list[DashboardCommercialLine]],
) -> list[DashboardDistributionPoint]:
    buckets: dict[str, dict[str, object]] = {}
    for article_id in article_ids:
        state = states_by_id.get(article_id)
        if state is None:
            continue
        key = str(state.famille_code)
        bucket = buckets.setdefault(
            key,
            {
                "label": f"{state.famille_code} — {article_repository.get_family_label(state.famille_code)}",
                "article_ids": set(),
                "commercial_lines": 0,
                "stock_quantity": Decimal("0"),
                "stock_value": Decimal("0"),
                "consumption_quantity": Decimal("0"),
                "consumption_value": Decimal("0"),
            },
        )
        bucket["article_ids"].add(article_id)  # type: ignore[union-attr]
        lines = commercials_by_article.get(article_id, [])
        consumption_quantity = _article_consumption_quantity(
            consumptions_by_article.get(article_id, [])
        )
        bucket["commercial_lines"] = int(bucket["commercial_lines"]) + len(lines)
        bucket["stock_quantity"] = Decimal(str(bucket["stock_quantity"])) + _article_stock_quantity(lines)
        bucket["stock_value"] = Decimal(str(bucket["stock_value"])) + _article_stock_value(lines)
        bucket["consumption_quantity"] = Decimal(str(bucket["consumption_quantity"])) + consumption_quantity
        bucket["consumption_value"] = Decimal(str(bucket["consumption_value"])) + (
            consumption_quantity * _article_unit_price(lines)
        )
    return _distribution_points_from_buckets(buckets)


def _build_depot_distribution(
    article_ids: list[int],
    consumptions_by_article: dict[int, list[DashboardConsumptionRow]],
    commercials_by_article: dict[int, list[DashboardCommercialLine]],
) -> list[DashboardDistributionPoint]:
    buckets: dict[str, dict[str, object]] = {}
    for article_id in article_ids:
        lines = commercials_by_article.get(article_id, [])
        article_consumption = _article_consumption_quantity(
            consumptions_by_article.get(article_id, [])
        )
        total_stock_value = _article_stock_value(lines)
        total_line_count = max(1, len(lines))
        unit_price = _article_unit_price(lines)
        for line in lines:
            key = str(line.code_depot)
            label = (
                f"{line.code_depot} — {line.depot_label}"
                if line.depot_label
                else str(line.code_depot)
            )
            bucket = buckets.setdefault(
                key,
                {
                    "label": label,
                    "article_ids": set(),
                    "commercial_lines": 0,
                    "stock_quantity": Decimal("0"),
                    "stock_value": Decimal("0"),
                    "consumption_quantity": Decimal("0"),
                    "consumption_value": Decimal("0"),
                },
            )
            line_stock_value = Decimal(str(line.stock)) * line.prix
            share = (
                line_stock_value / total_stock_value
                if total_stock_value > 0
                else Decimal("1") / Decimal(total_line_count)
            )
            bucket["article_ids"].add(article_id)  # type: ignore[union-attr]
            bucket["commercial_lines"] = int(bucket["commercial_lines"]) + 1
            bucket["stock_quantity"] = Decimal(str(bucket["stock_quantity"])) + Decimal(str(line.stock))
            bucket["stock_value"] = Decimal(str(bucket["stock_value"])) + line_stock_value
            bucket["consumption_quantity"] = Decimal(str(bucket["consumption_quantity"])) + (article_consumption * share)
            bucket["consumption_value"] = Decimal(str(bucket["consumption_value"])) + (article_consumption * unit_price * share)
    return _distribution_points_from_buckets(buckets)


def _distribution_points_from_buckets(
    buckets: dict[str, dict[str, object]],
) -> list[DashboardDistributionPoint]:
    points = [
        DashboardDistributionPoint(
            key=key,
            label=str(bucket["label"]),
            article_count=len(bucket["article_ids"]),  # type: ignore[arg-type]
            commercial_lines=int(bucket["commercial_lines"]),
            stock_quantity=Decimal(str(bucket["stock_quantity"])),
            stock_value=Decimal(str(bucket["stock_value"])),
            consumption_quantity=Decimal(str(bucket["consumption_quantity"])),
            consumption_value=Decimal(str(bucket["consumption_value"])),
        )
        for key, bucket in buckets.items()
    ]
    points.sort(
        key=lambda item: (
            -item.article_count,
            -item.stock_value,
            item.label,
        )
    )
    return points


def _article_stock_quantity(lines: list[DashboardCommercialLine]) -> Decimal:
    return sum((Decimal(str(line.stock)) for line in lines), Decimal("0"))


def _article_stock_value(lines: list[DashboardCommercialLine]) -> Decimal:
    return sum(
        (Decimal(str(line.stock)) * line.prix for line in lines),
        Decimal("0"),
    )


def _article_unit_price(lines: list[DashboardCommercialLine]) -> Decimal:
    stock_quantity = _article_stock_quantity(lines)
    stock_value = _article_stock_value(lines)
    if stock_quantity > 0:
        return stock_value / stock_quantity
    if not lines:
        return Decimal("0")
    return sum((line.prix for line in lines), Decimal("0")) / Decimal(len(lines))


def _article_consumption_quantity(
    rows: list[DashboardConsumptionRow],
) -> Decimal:
    return sum((Decimal(str(row.qte)) for row in rows), Decimal("0"))


def _calendar_months(period_start: date, reference_date: date) -> list[date]:
    months: list[date] = []
    current = date(period_start.year, period_start.month, 1)
    final = date(reference_date.year, reference_date.month, 1)
    while current <= final:
        months.append(current)
        current = date(
            current.year + (current.month == 12),
            current.month % 12 + 1,
            1,
        )
    return months


def _valid_cache_rows_by_article(
    states: list[DemandState],
    previsions: list[Prevision],
) -> dict[int, list[Prevision]]:
    states_by_id = {state.article_id: state for state in states}
    rows_by_signature: dict[
        tuple[int, str, date, int, Decimal],
        list[Prevision],
    ] = defaultdict(list)
    for row in previsions:
        key = (
            row.id_article,
            row.model_name,
            row.history_until_week_end,
            row.source_consumption_count,
            Decimal(str(row.source_consumption_total_qte)),
        )
        rows_by_signature[key].append(row)

    valid_by_article: dict[int, list[Prevision]] = {}
    for article_id, state in states_by_id.items():
        if state.last_consumption_date is None:
            continue
        _, history_until_week_end = get_week_bounds(
            state.last_consumption_date
        )
        candidates: list[list[Prevision]] = []
        for signature, rows in rows_by_signature.items():
            if (
                signature[0] != article_id
                or signature[2] != history_until_week_end
                or signature[3] != state.consumption_count
                or signature[4] != state.consumption_total
            ):
                continue
            ordered_rows = sorted(rows, key=lambda item: item.week_start)
            contiguous_rows = _contiguous_cache_rows(
                ordered_rows,
                history_until_week_end=history_until_week_end,
            )
            if len(contiguous_rows) >= MIN_VALID_CACHE_WEEKS:
                candidates.append(contiguous_rows)

        if candidates:
            valid_by_article[article_id] = max(
                candidates,
                key=lambda rows: (
                    len(rows),
                    max(row.created_at for row in rows),
                ),
            )
    return valid_by_article


def _contiguous_cache_rows(
    rows: list[Prevision],
    *,
    history_until_week_end: date,
) -> list[Prevision]:
    expected_week_start = history_until_week_end + timedelta(days=1)
    contiguous: list[Prevision] = []
    for row in rows:
        if (
            row.week_start != expected_week_start
            or row.week_end != expected_week_start + timedelta(days=6)
        ):
            break
        contiguous.append(row)
        expected_week_start += timedelta(days=7)
    return contiguous


def _calculate_cached_risks(
    *,
    reference_date: date | None,
    states: list[DemandState],
    cache_by_article: dict[int, list[Prevision]],
    consumptions_by_article: dict[int, list[DashboardConsumptionRow]],
    commercials_by_article: dict[int, list[DashboardCommercialLine]],
) -> list[RiskArticleResponse]:
    if reference_date is None:
        return []

    states_by_id = {state.article_id: state for state in states}
    risk_items: list[RiskArticleResponse] = []
    for article_id, rows in cache_by_article.items():
        state = states_by_id[article_id]
        consumption_rows = consumptions_by_article.get(article_id, [])
        demand_analysis = analyze_demand(
            state.famille_code,
            consumption_rows,
        )
        if (
            not demand_analysis.can_forecast
            or demand_analysis.demand_class is None
            or demand_analysis.adi is None
            or demand_analysis.cv2 is None
            or state.last_consumption_date is None
        ):
            continue

        commercial_rows = commercials_by_article.get(article_id, [])
        risk_commercials = [
            RiskCommercialLine(
                id_article=line.article_id,
                idarticulo=line.idarticulo,
                articulo=line.articulo,
                stock=line.stock,
                lot=line.lot,
                date_peremption=line.date_peremption,
                depot_label=line.depot_label,
            )
            for line in commercial_rows
        ]
        latest_expiry_date = max(
            (
                line.date_peremption
                for line in commercial_rows
                if line.date_peremption is not None
            ),
            default=None,
        )
        first_row = rows[0]
        forecast = ArticleForecastResponse(
            article_id=article_id,
            model_name=first_row.model_name,
            ensemble_strategy="cached_dashboard",
            horizon_mode=(
                "expiry_date"
                if latest_expiry_date is not None
                else "next_year"
            ),
            horizon_weeks=len(rows),
            reference_date=state.last_consumption_date,
            latest_expiry_date=latest_expiry_date,
            target_date=latest_expiry_date,
            forecast_until_week_end=rows[-1].week_end,
            from_cache=True,
            classe=demand_analysis.demand_class,
            adi=demand_analysis.adi,
            cv2=demand_analysis.cv2,
            positive_weeks=demand_analysis.positive_weeks,
            history_until_week_end=first_row.history_until_week_end,
            source_consumption_count=state.consumption_count,
            source_consumption_total_qte=state.consumption_total,
            stock_securite=first_row.stock_securite,
            point_cmd=first_row.point_cmd,
            parameters=ForecastParameters(
                lead_time_weeks=26,
                safety_factor=Decimal("1.65"),
                sigma_delay=Decimal("0"),
            ),
            history_weekly=[
                ForecastHistoryPoint(
                    week_start=week.week_start,
                    week_end=week.week_end,
                    qte=week.quantity,
                )
                for week in demand_analysis.weekly_series
            ],
            forecast_weekly=[
                ForecastWeeklyPoint(
                    week_start=row.week_start,
                    week_end=row.week_end,
                    qte_prevue=row.qte_prevue,
                )
                for row in rows
            ],
        )
        article = SimpleNamespace(
            id_article=state.article_id,
            nomenclature=state.nomenclature,
            dci=state.dci,
            famille_code=state.famille_code,
        )
        risk_items.append(
            risk_service._build_risk_article(
                article=article,
                commercial_lines=risk_commercials,
                consumption_rows=consumption_rows,
                forecast=forecast,
                reference_date=reference_date,
            )
        )
    return risk_items


def _count_shortage_levels(
    risk_items: list[RiskArticleResponse],
) -> dict[str, int]:
    counts = {"high": 0, "medium": 0, "low": 0}
    for item in risk_items:
        counts[item.shortage.level] += 1
    return counts


def _count_expiry_levels(
    risk_items: list[RiskArticleResponse],
) -> dict[str, int]:
    counts = {"high": 0, "medium": 0, "low": 0, "unknown": 0}
    for item in risk_items:
        percent = item.expiry.worst_percent
        if percent is None:
            counts["unknown"] += 1
            continue
        safe_percent = max(Decimal("0"), Decimal(str(percent)))
        if safe_percent > Decimal("70"):
            counts["high"] += 1
        elif safe_percent > Decimal("30"):
            counts["medium"] += 1
        else:
            counts["low"] += 1
    return counts


def _build_shortage_priorities(
    risk_items: list[RiskArticleResponse],
    *,
    limit: int | None = PRIORITY_LIMIT,
) -> list[DashboardShortagePriorityItem]:
    severity = {"high": 3, "medium": 2, "low": 1}
    ordered = sorted(
        risk_items,
        key=lambda item: (
            -severity[item.shortage.level],
            -Decimal(str(item.manque_qte or 0)),
            item.nearest_expiry_date or date.max,
            item.article_id,
        ),
    )
    return [
        DashboardShortagePriorityItem(
            article_id=item.article_id,
            nomenclature=item.nomenclature,
            stock_total=item.stock_total,
            prevision_qte=item.prevision_qte,
            manque_qte=item.manque_qte,
            shortage_level=item.shortage.level,
            nearest_expiry_date=item.nearest_expiry_date,
        )
        for item in (ordered if limit is None else ordered[:limit])
    ]


def _build_expiry_priorities(
    risk_items: list[RiskArticleResponse],
    commercials_by_article: dict[int, list[DashboardCommercialLine]],
    *,
    limit: int | None = PRIORITY_LIMIT,
) -> list[DashboardExpiryPriorityItem]:
    commercial_by_id = {
        line.idarticulo: line
        for lines in commercials_by_article.values()
        for line in lines
    }
    candidates: list[DashboardExpiryPriorityItem] = []
    for item in risk_items:
        for line in item.commercial_lines:
            if line.expiry_risk_percent is None:
                continue
            percent = max(
                Decimal("0"),
                Decimal(str(line.expiry_risk_percent)),
            )
            source = commercial_by_id.get(line.idarticulo)
            if source is None:
                continue
            estimated_value_exposed = (
                Decimal(str(line.stock_initial))
                * source.prix
                * percent
                / Decimal("100")
            )
            candidates.append(
                DashboardExpiryPriorityItem(
                    article_id=item.article_id,
                    nomenclature=item.nomenclature,
                    commercial_article=line.articulo,
                    lot=line.lot,
                    expiry_date=line.expiry_date,
                    stock_quantity=line.stock_initial,
                    expiry_percent=percent,
                    estimated_value_exposed=estimated_value_exposed,
                )
            )
    candidates.sort(
        key=lambda item: (
            -item.expiry_percent,
            item.expiry_date or date.max,
            item.article_id,
        )
    )
    return candidates if limit is None else candidates[:limit]


def _risk_coverage(
    *,
    forecastable_articles: int,
    evaluated_articles: int,
) -> RiskCoverage:
    if forecastable_articles == 0:
        return "none"
    if evaluated_articles >= forecastable_articles:
        return "complete"
    return "partial"


def _subtract_calendar_months(value: date, months: int) -> date:
    total_months = (value.year * 12 + value.month - 1) - months
    target_year, zero_based_month = divmod(total_months, 12)
    target_month = zero_based_month + 1
    month_end = (
        date(target_year + (target_month == 12), target_month % 12 + 1, 1)
        - timedelta(days=1)
    ).day
    return date(target_year, target_month, min(value.day, month_end))


def _last_calendar_months_start(value: date, months: int) -> date:
    if months < 1:
        raise ValueError("months must be at least 1")
    current_month_start = date(value.year, value.month, 1)
    return _subtract_calendar_months(current_month_start, months - 1)
