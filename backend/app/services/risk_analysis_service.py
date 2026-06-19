from __future__ import annotations

from calendar import monthrange
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Literal


RiskLevel = Literal["high", "medium", "low"]
CoverageStatus = Literal["stockout", "beyond_horizon"]
ExpiryCalculationStatus = Literal[
    "forecast",
    "historical_fallback",
    "beyond_forecast_horizon",
    "missing_expiry",
]

QUANTITY_QUANTUM = Decimal("0.001")
SCORE_QUANTUM = Decimal("0.000001")
PERCENT_QUANTUM = Decimal("0.001")
COVERAGE_QUANTUM = Decimal("0.001")


@dataclass(frozen=True)
class ShortageRiskResult:
    stock_total: Decimal
    stock_securite: Decimal
    point_cmd: Decimal
    coverage_days: Decimal | None
    stockout_date: date | None
    coverage_status: CoverageStatus
    risk_level: RiskLevel
    shortage_warning: bool


@dataclass(frozen=True)
class CommercialExpiryResult:
    line_id: int | str
    commercial_name: str | None
    lot: str | None
    depot_label: str | None
    stock_initial: Decimal
    expiry_date: date | None
    remaining_at_expiry: Decimal | None
    prevision_qte: Decimal | None
    expiry_risk_score: Decimal | None
    expiry_risk_percent: Decimal | None
    calculation_status: ExpiryCalculationStatus


@dataclass(frozen=True)
class FEFOSimulationResult:
    lines: tuple[CommercialExpiryResult, ...]
    deficit_quantity: Decimal
    stockout_date: date | None
    shortage_warning: bool
    forecast_horizon_end: date | None


@dataclass(frozen=True)
class ArticleExpirySummary:
    nearest_expiry_date: date | None
    worst_expiry_risk_score: Decimal | None
    worst_expiry_risk_percent: Decimal | None
    expiry_warning: bool
    calculation_status: ExpiryCalculationStatus


@dataclass(frozen=True)
class TraditionalConsumptionResult:
    stock_min_trad: Decimal
    stock_max_trad: Decimal
    point_cmd_trad: Decimal


@dataclass
class _CommercialLineState:
    original_index: int
    line_id: int | str
    commercial_name: str | None
    lot: str | None
    depot_label: str | None
    stock_initial: Decimal
    expiry_date: date | None
    remaining: Decimal
    active: bool = True


def calculate_shortage_risk(
    *,
    reference_date: date,
    stock_total: Decimal | float | int,
    stock_securite: Decimal | float | int,
    point_cmd: Decimal | float | int,
    forecast_weekly: Sequence[Any],
) -> ShortageRiskResult:
    """Calculate article-level stock coverage and shortage severity."""

    safe_stock = _non_negative_decimal(stock_total)
    safe_safety_stock = _non_negative_decimal(stock_securite)
    safe_reorder_point = _non_negative_decimal(point_cmd)

    if safe_stock <= 0:
        return ShortageRiskResult(
            stock_total=Decimal("0"),
            stock_securite=_quantity(safe_safety_stock),
            point_cmd=_quantity(safe_reorder_point),
            coverage_days=Decimal("0"),
            stockout_date=reference_date,
            coverage_status="stockout",
            risk_level="high",
            shortage_warning=True,
        )

    daily_demand, forecast_horizon_end = _build_daily_forecast(
        forecast_weekly,
        reference_date=reference_date,
    )
    coverage_days: Decimal | None = None
    stockout_date: date | None = None

    if forecast_horizon_end is not None:
        first_coverage_date = reference_date + timedelta(days=1)
        remaining_stock = safe_stock
        current_date = first_coverage_date

        while current_date <= forecast_horizon_end:
            demand = daily_demand.get(current_date, Decimal("0"))
            if demand > 0 and demand >= remaining_stock:
                completed_days = Decimal((current_date - first_coverage_date).days)
                fraction_of_day = remaining_stock / demand
                coverage_days = _coverage(completed_days + fraction_of_day)
                stockout_date = current_date
                break

            remaining_stock -= demand
            current_date += timedelta(days=1)

    coverage_status: CoverageStatus = (
        "stockout" if coverage_days is not None else "beyond_horizon"
    )
    risk_level = classify_shortage_risk(
        stock_total=safe_stock,
        stock_securite=safe_safety_stock,
        point_cmd=safe_reorder_point,
        coverage_days=coverage_days,
    )

    return ShortageRiskResult(
        stock_total=_quantity(safe_stock),
        stock_securite=_quantity(safe_safety_stock),
        point_cmd=_quantity(safe_reorder_point),
        coverage_days=coverage_days,
        stockout_date=stockout_date,
        coverage_status=coverage_status,
        risk_level=risk_level,
        shortage_warning=risk_level != "low",
    )


def classify_shortage_risk(
    *,
    stock_total: Decimal | float | int,
    stock_securite: Decimal | float | int,
    point_cmd: Decimal | float | int,
    coverage_days: Decimal | float | int | None,
) -> RiskLevel:
    """Classify shortage risk in the required high-to-low priority order."""

    safe_stock = _non_negative_decimal(stock_total)
    safe_safety_stock = _non_negative_decimal(stock_securite)
    safe_reorder_point = _non_negative_decimal(point_cmd)
    safe_coverage = (
        None if coverage_days is None else _non_negative_decimal(coverage_days)
    )

    if safe_stock <= safe_safety_stock:
        return "high"
    if safe_coverage is not None and safe_coverage < Decimal("30"):
        return "high"
    if safe_stock <= safe_reorder_point:
        return "medium"
    if safe_coverage is not None and safe_coverage < Decimal("90"):
        return "medium"
    return "low"


def simulate_fefo_expiry(
    *,
    reference_date: date,
    commercial_lines: Sequence[Any],
    forecast_weekly: Sequence[Any],
    fallback_average_daily_demand: Decimal | float | int | None = None,
) -> FEFOSimulationResult:
    """Simulate article demand across commercial lines using FEFO allocation."""

    states = _prepare_commercial_lines(commercial_lines)
    daily_forecast, forecast_horizon_end = _build_daily_forecast(
        forecast_weekly,
        reference_date=reference_date,
    )
    fallback_was_provided = fallback_average_daily_demand is not None
    fallback_daily_demand = _non_negative_decimal(
        fallback_average_daily_demand
        if fallback_average_daily_demand is not None
        else 0
    )
    results_by_index: dict[int, CommercialExpiryResult] = {}

    for state in states:
        if state.expiry_date is None:
            continue
        if state.expiry_date <= reference_date:
            results_by_index[state.original_index] = _build_expiry_result(
                state,
                remaining_at_expiry=state.remaining,
                calculation_status="forecast",
            )
            state.active = False

    future_expiry_dates = [
        state.expiry_date
        for state in states
        if state.expiry_date is not None and state.expiry_date > reference_date
    ]
    latest_expiry_date = max(future_expiry_dates, default=None)
    if fallback_was_provided:
        simulation_end = latest_expiry_date
    elif forecast_horizon_end is not None and latest_expiry_date is not None:
        simulation_end = min(forecast_horizon_end, latest_expiry_date)
    else:
        simulation_end = None

    deficit_quantity = Decimal("0")
    first_deficit_date: date | None = None
    current_date = reference_date + timedelta(days=1)

    while simulation_end is not None and current_date <= simulation_end:
        for state in states:
            if (
                state.active
                and state.expiry_date is not None
                and state.expiry_date < current_date
            ):
                state.active = False

        demand = _demand_for_date(
            current_date,
            daily_forecast=daily_forecast,
            forecast_horizon_end=forecast_horizon_end,
            fallback_was_provided=fallback_was_provided,
            fallback_daily_demand=fallback_daily_demand,
        )
        remaining_demand = demand

        for state in states:
            if not state.active or state.remaining <= 0:
                continue
            if state.expiry_date is not None and state.expiry_date < current_date:
                continue

            consumed = min(state.remaining, remaining_demand)
            state.remaining -= consumed
            remaining_demand -= consumed
            if remaining_demand <= 0:
                break

        if remaining_demand > 0:
            deficit_quantity += remaining_demand
            if first_deficit_date is None:
                first_deficit_date = current_date

        for state in states:
            if state.active and state.expiry_date == current_date:
                results_by_index[state.original_index] = _build_expiry_result(
                    state,
                    remaining_at_expiry=state.remaining,
                    calculation_status=_expiry_status(
                        state.expiry_date,
                        forecast_horizon_end=forecast_horizon_end,
                        fallback_was_provided=fallback_was_provided,
                    ),
                )
                state.active = False

        current_date += timedelta(days=1)

    for state in states:
        if state.original_index in results_by_index:
            continue
        if state.expiry_date is None:
            results_by_index[state.original_index] = _build_unknown_expiry_result(
                state,
                calculation_status="missing_expiry",
            )
        elif (
            forecast_horizon_end is None
            or state.expiry_date > forecast_horizon_end
        ) and not fallback_was_provided:
            results_by_index[state.original_index] = _build_unknown_expiry_result(
                state,
                calculation_status="beyond_forecast_horizon",
            )
        else:
            results_by_index[state.original_index] = _build_expiry_result(
                state,
                remaining_at_expiry=state.remaining,
                calculation_status=_expiry_status(
                    state.expiry_date,
                    forecast_horizon_end=forecast_horizon_end,
                    fallback_was_provided=fallback_was_provided,
                ),
            )

    ordered_results = tuple(
        results_by_index[state.original_index]
        for state in states
    )
    return FEFOSimulationResult(
        lines=ordered_results,
        deficit_quantity=_quantity(deficit_quantity),
        stockout_date=first_deficit_date,
        shortage_warning=deficit_quantity > 0,
        forecast_horizon_end=forecast_horizon_end,
    )


def summarize_article_expiry(
    expiry_lines: Iterable[CommercialExpiryResult | Mapping[str, Any] | Any],
) -> ArticleExpirySummary:
    """Build the parent-level expiry summary from commercial line results."""

    lines = list(expiry_lines)
    expiry_dates = [
        expiry_date
        for line in lines
        if (expiry_date := _optional_date(_value(line, "expiry_date"))) is not None
    ]
    calculable_lines = [
        line
        for line in lines
        if _value(line, "expiry_risk_score") is not None
    ]

    worst_score: Decimal | None = None
    if calculable_lines:
        worst_score = max(
            _bounded_score(_value(line, "expiry_risk_score"))
            for line in calculable_lines
        )

    statuses = {
        _value(line, "calculation_status")
        for line in lines
    }
    if "historical_fallback" in statuses:
        summary_status: ExpiryCalculationStatus = "historical_fallback"
    elif calculable_lines:
        summary_status = "forecast"
    elif "beyond_forecast_horizon" in statuses:
        summary_status = "beyond_forecast_horizon"
    else:
        summary_status = "missing_expiry"

    return ArticleExpirySummary(
        nearest_expiry_date=min(expiry_dates, default=None),
        worst_expiry_risk_score=worst_score,
        worst_expiry_risk_percent=(
            _percent(worst_score * Decimal("100"))
            if worst_score is not None
            else None
        ),
        expiry_warning=worst_score is not None and worst_score > 0,
        calculation_status=summary_status,
    )


def calculate_traditional_consumption(
    *,
    reference_date: date,
    consumption_rows: Iterable[Any],
) -> TraditionalConsumptionResult:
    """Calculate trailing 4-, 12-, and 15-calendar-month consumption totals."""

    lower_4_months = _subtract_calendar_months(reference_date, 4)
    lower_12_months = _subtract_calendar_months(reference_date, 12)
    lower_15_months = _subtract_calendar_months(reference_date, 15)
    point_cmd_trad = Decimal("0")
    stock_min_trad = Decimal("0")
    stock_max_trad = Decimal("0")

    for row in consumption_rows:
        consumption_date = _optional_date(
            _value(row, "date_consommation", "date")
        )
        if consumption_date is None or consumption_date > reference_date:
            continue

        quantity = _non_negative_decimal(
            _value(row, "qte", "quantity", default=0)
        )
        if consumption_date > lower_15_months:
            stock_max_trad += quantity
        if consumption_date > lower_12_months:
            stock_min_trad += quantity
        if consumption_date > lower_4_months:
            point_cmd_trad += quantity

    return TraditionalConsumptionResult(
        stock_min_trad=_quantity(stock_min_trad),
        stock_max_trad=_quantity(stock_max_trad),
        point_cmd_trad=_quantity(point_cmd_trad),
    )


def _build_daily_forecast(
    forecast_weekly: Sequence[Any],
    *,
    reference_date: date,
) -> tuple[dict[date, Decimal], date | None]:
    daily_demand: dict[date, Decimal] = {}
    forecast_horizon_end: date | None = None
    first_future_date = reference_date + timedelta(days=1)

    for point in forecast_weekly:
        week_start = _required_date(_value(point, "week_start"), "week_start")
        week_end = _required_date(_value(point, "week_end"), "week_end")
        if week_end < week_start:
            raise ValueError("Forecast week_end cannot precede week_start.")
        if week_end <= reference_date:
            continue

        forecast_horizon_end = (
            week_end
            if forecast_horizon_end is None
            else max(forecast_horizon_end, week_end)
        )
        daily_quantity = (
            _non_negative_decimal(
                _value(point, "qte_prevue", "quantity", "qte", default=0)
            )
            / Decimal("7")
        )
        current_date = max(week_start, first_future_date)
        while current_date <= week_end:
            daily_demand[current_date] = (
                daily_demand.get(current_date, Decimal("0"))
                + daily_quantity
            )
            current_date += timedelta(days=1)

    return daily_demand, forecast_horizon_end


def _prepare_commercial_lines(
    commercial_lines: Sequence[Any],
) -> list[_CommercialLineState]:
    states: list[_CommercialLineState] = []
    for index, line in enumerate(commercial_lines):
        line_id = _value(line, "line_id", "idarticulo", "id", default=index)
        if not isinstance(line_id, (int, str)):
            line_id = str(line_id)
        stock_initial = _non_negative_decimal(
            _value(line, "stock_initial", "stock", default=0)
        )
        states.append(
            _CommercialLineState(
                original_index=index,
                line_id=line_id,
                commercial_name=_optional_string(
                    _value(line, "commercial_name", "articulo", "name")
                ),
                lot=_optional_string(_value(line, "lot")),
                depot_label=_optional_string(
                    _value(line, "depot_label", "depot")
                ),
                stock_initial=stock_initial,
                expiry_date=_optional_date(
                    _value(line, "expiry_date", "date_peremption")
                ),
                remaining=stock_initial,
            )
        )

    states.sort(
        key=lambda state: (
            state.expiry_date is None,
            state.expiry_date or date.max,
            _stable_identifier_key(state.line_id),
            state.original_index,
        )
    )
    return states


def _demand_for_date(
    current_date: date,
    *,
    daily_forecast: Mapping[date, Decimal],
    forecast_horizon_end: date | None,
    fallback_was_provided: bool,
    fallback_daily_demand: Decimal,
) -> Decimal:
    if current_date in daily_forecast:
        return daily_forecast[current_date]
    if (
        fallback_was_provided
        and (
            forecast_horizon_end is None
            or current_date > forecast_horizon_end
        )
    ):
        return fallback_daily_demand
    return Decimal("0")


def _expiry_status(
    expiry_date: date,
    *,
    forecast_horizon_end: date | None,
    fallback_was_provided: bool,
) -> ExpiryCalculationStatus:
    if forecast_horizon_end is not None and expiry_date <= forecast_horizon_end:
        return "forecast"
    if fallback_was_provided:
        return "historical_fallback"
    return "beyond_forecast_horizon"


def _build_expiry_result(
    state: _CommercialLineState,
    *,
    remaining_at_expiry: Decimal,
    calculation_status: ExpiryCalculationStatus,
) -> CommercialExpiryResult:
    safe_remaining = min(
        state.stock_initial,
        _non_negative_decimal(remaining_at_expiry),
    )
    score = (
        Decimal("0")
        if state.stock_initial <= 0
        else _bounded_score(safe_remaining / state.stock_initial)
    )
    allocated_demand = min(
        state.stock_initial,
        max(Decimal("0"), state.stock_initial - safe_remaining),
    )
    return CommercialExpiryResult(
        line_id=state.line_id,
        commercial_name=state.commercial_name,
        lot=state.lot,
        depot_label=state.depot_label,
        stock_initial=_quantity(state.stock_initial),
        expiry_date=state.expiry_date,
        remaining_at_expiry=_quantity(safe_remaining),
        prevision_qte=_quantity(allocated_demand),
        expiry_risk_score=score,
        expiry_risk_percent=_percent(score * Decimal("100")),
        calculation_status=calculation_status,
    )


def _build_unknown_expiry_result(
    state: _CommercialLineState,
    *,
    calculation_status: ExpiryCalculationStatus,
) -> CommercialExpiryResult:
    return CommercialExpiryResult(
        line_id=state.line_id,
        commercial_name=state.commercial_name,
        lot=state.lot,
        depot_label=state.depot_label,
        stock_initial=_quantity(state.stock_initial),
        expiry_date=state.expiry_date,
        remaining_at_expiry=None,
        prevision_qte=None,
        expiry_risk_score=None,
        expiry_risk_percent=None,
        calculation_status=calculation_status,
    )


def _subtract_calendar_months(value: date, months: int) -> date:
    total_months = (value.year * 12 + value.month - 1) - months
    target_year, zero_based_month = divmod(total_months, 12)
    target_month = zero_based_month + 1
    target_day = min(value.day, monthrange(target_year, target_month)[1])
    return date(target_year, target_month, target_day)


def _value(
    item: Any,
    *names: str,
    default: Any = None,
) -> Any:
    if isinstance(item, Mapping):
        for name in names:
            if name in item:
                return item[name]
        return default

    for name in names:
        if hasattr(item, name):
            return getattr(item, name)
    return default


def _non_negative_decimal(value: Any) -> Decimal:
    try:
        decimal_value = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("0")
    if not decimal_value.is_finite() or decimal_value < 0:
        return Decimal("0")
    return decimal_value


def _bounded_score(value: Any) -> Decimal:
    decimal_value = _non_negative_decimal(value)
    return min(decimal_value, Decimal("1")).quantize(
        SCORE_QUANTUM,
        rounding=ROUND_HALF_UP,
    )


def _quantity(value: Decimal) -> Decimal:
    return _non_negative_decimal(value).quantize(
        QUANTITY_QUANTUM,
        rounding=ROUND_HALF_UP,
    )


def _coverage(value: Decimal) -> Decimal:
    return _non_negative_decimal(value).quantize(
        COVERAGE_QUANTUM,
        rounding=ROUND_HALF_UP,
    )


def _percent(value: Decimal) -> Decimal:
    return _non_negative_decimal(value).quantize(
        PERCENT_QUANTUM,
        rounding=ROUND_HALF_UP,
    )


def _optional_date(value: Any) -> date | None:
    if value is None:
        return None
    if not isinstance(value, date):
        raise TypeError("Expected a date value.")
    return value


def _required_date(value: Any, field_name: str) -> date:
    parsed = _optional_date(value)
    if parsed is None:
        raise ValueError(f"{field_name} is required.")
    return parsed


def _optional_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _stable_identifier_key(value: int | str) -> tuple[int, Decimal | str]:
    if isinstance(value, int):
        return (0, Decimal(value))
    return (1, value)
