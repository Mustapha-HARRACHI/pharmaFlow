from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.services.demand_analysis_service import (
    aggregate_weekly_demand,
    analyze_demand,
    get_week_bounds,
)


@dataclass(frozen=True)
class ConsumptionStub:
    date_consommation: date
    qte: Decimal


def _consumption(consumption_date: date, quantity: str) -> ConsumptionStub:
    return ConsumptionStub(
        date_consommation=consumption_date,
        qte=Decimal(quantity),
    )


def test_get_week_bounds_uses_monday_and_sunday() -> None:
    week_start, week_end = get_week_bounds(date(2026, 3, 4))

    assert week_start == date(2026, 3, 2)
    assert week_start.weekday() == 0
    assert week_end == date(2026, 3, 8)
    assert week_end.weekday() == 6


def test_aggregate_weekly_demand_groups_calendar_weeks_and_fills_missing_weeks() -> None:
    consumptions = [
        _consumption(date(2026, 3, 4), "3"),
        _consumption(date(2026, 3, 8), "2"),
        _consumption(date(2026, 3, 18), "7"),
    ]

    weekly_series = aggregate_weekly_demand(consumptions)

    assert [
        (week.week_start, week.week_end, week.quantity)
        for week in weekly_series
    ] == [
        (date(2026, 3, 2), date(2026, 3, 8), Decimal("5")),
        (date(2026, 3, 9), date(2026, 3, 15), Decimal("0")),
        (date(2026, 3, 16), date(2026, 3, 22), Decimal("7")),
    ]

    analysis = analyze_demand(900, consumptions)
    assert analysis.weekly_series == weekly_series
    assert analysis.positive_weeks == 2
    assert analysis.adi == 1.5
    assert analysis.cv2 == pytest.approx(2 / 36)
    assert analysis.demand_class == "intermittent"
    assert analysis.can_forecast is False


def test_analyze_demand_skips_weekly_calculation_for_non_900_family() -> None:
    analysis = analyze_demand(
        901,
        [_consumption(date(2026, 3, 4), "10")],
    )

    assert analysis.weekly_series == ()
    assert analysis.positive_weeks == 0
    assert analysis.adi is None
    assert analysis.cv2 is None
    assert analysis.demand_class is None
    assert analysis.can_forecast is False


@pytest.mark.parametrize("positive_weeks", [0, 1])
def test_analyze_demand_requires_two_positive_weeks_for_profile(
    positive_weeks: int,
) -> None:
    consumptions = (
        []
        if positive_weeks == 0
        else [_consumption(date(2026, 3, 4), "10")]
    )

    analysis = analyze_demand(900, consumptions)

    assert analysis.positive_weeks == positive_weeks
    assert analysis.adi is None
    assert analysis.cv2 is None
    assert analysis.demand_class is None
    assert analysis.can_forecast is False


@pytest.mark.parametrize(
    ("positive_weeks", "can_forecast"),
    [
        (2, False),
        (3, False),
        (4, False),
        (5, True),
    ],
)
def test_analyze_demand_separates_profile_from_forecast_eligibility(
    positive_weeks: int,
    can_forecast: bool,
) -> None:
    consumptions = [
        _consumption(date(2026, 3, 2) + timedelta(weeks=week), "10")
        for week in range(positive_weeks)
    ]

    analysis = analyze_demand(900, consumptions)

    assert analysis.positive_weeks == positive_weeks
    assert analysis.adi == 1
    assert analysis.cv2 == 0
    assert analysis.demand_class == "smooth"
    assert analysis.can_forecast is can_forecast
