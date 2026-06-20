from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy.orm import Session

from app.models import Prevision
from app.repositories import dashboard_repository
from app.repositories.dashboard_repository import (
    DashboardCommercialLine,
    DashboardConsumptionRow,
    DemandState,
)
from app.repositories.risk_repository import RiskCommercialLine
from app.schemas.dashboard import (
    DashboardCharts,
    DashboardConsumption,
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
from app.services import risk_service
from app.services.demand_analysis_service import (
    MIN_POSITIVE_WEEKS_FOR_FORECAST,
    analyze_demand,
    get_week_bounds,
)


MIN_VALID_CACHE_WEEKS = 52
PRIORITY_LIMIT = 5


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
    forecastable_articles = len(forecastable_states)
    risk_coverage = _risk_coverage(
        forecastable_articles=forecastable_articles,
        evaluated_articles=evaluated_articles,
    )
    expiry_horizons = dashboard_repository.get_expiry_horizon_aggregate(
        db,
        reference_date=reference_date,
        thirty_day_date=(
            reference_date + timedelta(days=30)
            if reference_date is not None
            else None
        ),
        ninety_day_date=(
            reference_date + timedelta(days=90)
            if reference_date is not None
            else None
        ),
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
        consumption=DashboardConsumption(
            total_quantity=consumption.total_quantity,
            last_12_months_quantity=consumption.last_12_months_quantity,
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
            expired_or_due=expiry_horizons.expired_or_due,
            less_30_days=expiry_horizons.less_30_days,
            between_30_90_days=expiry_horizons.between_30_90_days,
            more_90_days=expiry_horizons.more_90_days,
            missing_expiry=expiry_horizons.missing_expiry,
        ),
        charts=DashboardCharts(
            monthly_consumption=[
                DashboardMonthlyConsumptionPoint(
                    month=row.month,
                    quantity=row.quantity,
                )
                for row in dashboard_repository.list_monthly_consumption(
                    db,
                    reference_date=reference_date,
                    period_start=period_start,
                )
            ],
            top_stock_value=[
                DashboardTopStockValuePoint(
                    article_id=row.article_id,
                    nomenclature=row.nomenclature,
                    stock_quantity=row.stock_quantity,
                    stock_value=row.stock_value,
                )
                for row in dashboard_repository.list_top_stock_value(db)
            ],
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
    )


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
        for item in ordered[:PRIORITY_LIMIT]
    ]


def _build_expiry_priorities(
    risk_items: list[RiskArticleResponse],
    commercials_by_article: dict[int, list[DashboardCommercialLine]],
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
    return candidates[:PRIORITY_LIMIT]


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
