from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal


DemandClass = Literal["smooth", "erratic", "intermittent", "lumpy"]

DEMAND_FAMILY_CODE = 900
MIN_POSITIVE_WEEKS_FOR_PROFILE = 2
MIN_POSITIVE_WEEKS_FOR_FORECAST = 5
ADI_THRESHOLD = 1.32
CV2_THRESHOLD = 0.49


@dataclass(frozen=True)
class WeeklyDemand:
    week_start: date
    week_end: date
    quantity: Decimal


@dataclass(frozen=True)
class DemandAnalysis:
    weekly_series: tuple[WeeklyDemand, ...]
    positive_weeks: int
    adi: float | None
    cv2: float | None
    demand_class: DemandClass | None
    can_forecast: bool


def get_week_bounds(consumption_date: date) -> tuple[date, date]:
    week_start = consumption_date - timedelta(days=consumption_date.weekday())
    return week_start, week_start + timedelta(days=6)


def aggregate_weekly_demand(consumptions: list[Any]) -> tuple[WeeklyDemand, ...]:
    if not consumptions:
        return ()

    quantities_by_week: dict[date, Decimal] = {}
    for consumption in consumptions:
        week_start, _ = get_week_bounds(consumption.date_consommation)
        quantities_by_week[week_start] = quantities_by_week.get(
            week_start,
            Decimal("0"),
        ) + Decimal(str(consumption.qte or 0))

    first_week_start = min(quantities_by_week)
    last_week_start = max(quantities_by_week)
    completed_series: list[WeeklyDemand] = []
    current_week_start = first_week_start

    while current_week_start <= last_week_start:
        completed_series.append(
            WeeklyDemand(
                week_start=current_week_start,
                week_end=current_week_start + timedelta(days=6),
                quantity=quantities_by_week.get(current_week_start, Decimal("0")),
            )
        )
        current_week_start += timedelta(days=7)

    return tuple(completed_series)


def analyze_demand(famille_code: int, consumptions: list[Any]) -> DemandAnalysis:
    if famille_code != DEMAND_FAMILY_CODE:
        return DemandAnalysis(
            weekly_series=(),
            positive_weeks=0,
            adi=None,
            cv2=None,
            demand_class=None,
            can_forecast=False,
        )

    weekly_series = aggregate_weekly_demand(consumptions)
    positive_values = [
        float(week.quantity)
        for week in weekly_series
        if week.quantity > 0
    ]
    positive_weeks = len(positive_values)
    can_forecast = positive_weeks >= MIN_POSITIVE_WEEKS_FOR_FORECAST

    if positive_weeks < MIN_POSITIVE_WEEKS_FOR_PROFILE:
        return DemandAnalysis(
            weekly_series=weekly_series,
            positive_weeks=positive_weeks,
            adi=None,
            cv2=None,
            demand_class=None,
            can_forecast=can_forecast,
        )

    adi = len(weekly_series) / positive_weeks
    mean_positive = sum(positive_values) / positive_weeks
    variance = sum(
        (value - mean_positive) ** 2
        for value in positive_values
    ) / (positive_weeks - 1)
    cv2 = variance / (mean_positive ** 2)

    return DemandAnalysis(
        weekly_series=weekly_series,
        positive_weeks=positive_weeks,
        adi=adi,
        cv2=cv2,
        demand_class=classify_demand(adi, cv2),
        can_forecast=can_forecast,
    )


def classify_demand(adi: float, cv2: float) -> DemandClass:
    if adi < ADI_THRESHOLD and cv2 < CV2_THRESHOLD:
        return "smooth"
    if adi < ADI_THRESHOLD and cv2 >= CV2_THRESHOLD:
        return "erratic"
    if adi >= ADI_THRESHOLD and cv2 < CV2_THRESHOLD:
        return "intermittent"
    return "lumpy"
