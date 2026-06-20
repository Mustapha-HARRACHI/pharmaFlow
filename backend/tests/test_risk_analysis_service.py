from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.services.risk_analysis_service import (
    calculate_commercial_shortage_risk,
    calculate_shortage_risk,
    calculate_traditional_consumption,
    simulate_sequential_commercial_risk,
    simulate_fefo_expiry,
    summarize_article_expiry,
)


REFERENCE_DATE = date(2026, 4, 29)


def _forecast_week(
    *,
    week_start: date,
    quantity: str | int,
) -> dict[str, object]:
    return {
        "week_start": week_start,
        "week_end": week_start + timedelta(days=6),
        "qte_prevue": Decimal(str(quantity)),
    }


def _commercial_line(
    line_id: int,
    *,
    stock: str | int,
    expiry_date: date | None,
) -> dict[str, object]:
    return {
        "idarticulo": line_id,
        "articulo": f"COMMERCIAL {line_id}",
        "stock": Decimal(str(stock)),
        "date_peremption": expiry_date,
        "lot": f"LOT-{line_id}",
        "depot_label": "CENTRAL",
    }


def _line_by_id(result: object, line_id: int):
    return next(line for line in result.lines if line.line_id == line_id)


def test_shortage_is_high_when_stock_is_at_safety_stock() -> None:
    result = calculate_shortage_risk(
        reference_date=REFERENCE_DATE,
        stock_total=10,
        stock_securite=10,
        point_cmd=30,
        forecast_weekly=[],
    )

    assert result.risk_level == "high"
    assert result.shortage_warning is True
    assert result.coverage_status == "beyond_horizon"


def test_shortage_is_high_when_coverage_is_below_30_days() -> None:
    result = calculate_shortage_risk(
        reference_date=REFERENCE_DATE,
        stock_total=20,
        stock_securite=5,
        point_cmd=10,
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=70,
            )
        ],
    )

    assert result.coverage_days == Decimal("2.000")
    assert result.risk_level == "high"


def test_shortage_is_medium_between_safety_stock_and_reorder_point() -> None:
    result = calculate_shortage_risk(
        reference_date=REFERENCE_DATE,
        stock_total=20,
        stock_securite=10,
        point_cmd=30,
        forecast_weekly=[],
    )

    assert result.risk_level == "medium"
    assert result.shortage_warning is True


def test_shortage_is_medium_when_coverage_is_between_30_and_89_days() -> None:
    forecast = [
        _forecast_week(
            week_start=REFERENCE_DATE + timedelta(days=1, weeks=week),
            quantity=7,
        )
        for week in range(13)
    ]

    result = calculate_shortage_risk(
        reference_date=REFERENCE_DATE,
        stock_total=45,
        stock_securite=5,
        point_cmd=10,
        forecast_weekly=forecast,
    )

    assert result.coverage_days == Decimal("45.000")
    assert result.risk_level == "medium"


@pytest.mark.parametrize(
    ("stock_total", "forecast", "expected_status"),
    [
        (
            90,
            [
                _forecast_week(
                    week_start=REFERENCE_DATE + timedelta(days=1, weeks=week),
                    quantity=7,
                )
                for week in range(13)
            ],
            "stockout",
        ),
        (100, [], "beyond_horizon"),
    ],
)
def test_shortage_is_low_at_90_days_or_beyond_horizon(
    stock_total: int,
    forecast: list[dict[str, object]],
    expected_status: str,
) -> None:
    result = calculate_shortage_risk(
        reference_date=REFERENCE_DATE,
        stock_total=stock_total,
        stock_securite=5,
        point_cmd=10,
        forecast_weekly=forecast,
    )

    assert result.risk_level == "low"
    assert result.coverage_status == expected_status
    assert result.shortage_warning is False
    if expected_status == "stockout":
        assert result.coverage_days == Decimal("90.000")


def test_non_positive_stock_is_immediately_high_risk() -> None:
    result = calculate_shortage_risk(
        reference_date=REFERENCE_DATE,
        stock_total=0,
        stock_securite=0,
        point_cmd=10,
        forecast_weekly=[],
    )

    assert result.risk_level == "high"
    assert result.coverage_days == Decimal("0")
    assert result.stockout_date == REFERENCE_DATE
    assert result.coverage_status == "stockout"


def test_zero_forecast_demand_with_positive_stock_is_beyond_horizon() -> None:
    result = calculate_shortage_risk(
        reference_date=REFERENCE_DATE,
        stock_total=100,
        stock_securite=10,
        point_cmd=50,
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=0,
            )
        ],
    )

    assert result.coverage_days is None
    assert result.stockout_date is None
    assert result.coverage_status == "beyond_horizon"
    assert result.risk_level == "low"


def test_stockout_crossing_inside_a_week_uses_prorated_daily_demand() -> None:
    result = calculate_shortage_risk(
        reference_date=REFERENCE_DATE,
        stock_total=25,
        stock_securite=1,
        point_cmd=2,
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE - timedelta(days=2),
                quantity=70,
            )
        ],
    )

    assert result.coverage_days == Decimal("2.500")
    assert result.stockout_date == REFERENCE_DATE + timedelta(days=3)


@pytest.mark.parametrize(
    ("stock_line", "expected_level"),
    [
        (0, "high"),
        (30, "high"),
        (40, "medium"),
        (50, "medium"),
        (51, "low"),
    ],
)
def test_commercial_rupture_compares_stock_with_prorated_article_demand(
    stock_line: int,
    expected_level: str,
) -> None:
    result = calculate_commercial_shortage_risk(
        reference_date=REFERENCE_DATE,
        stock_line=stock_line,
        line_expiry_date=REFERENCE_DATE + timedelta(days=4),
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=70,
            )
        ],
    )

    assert result.demand_until_expiry_qte == Decimal("40.000")
    assert result.rupture_level == expected_level


def test_commercial_rupture_is_low_for_zero_demand_and_positive_stock() -> None:
    result = calculate_commercial_shortage_risk(
        reference_date=REFERENCE_DATE,
        stock_line=1,
        line_expiry_date=REFERENCE_DATE + timedelta(days=4),
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=0,
            )
        ],
    )

    assert result.demand_until_expiry_qte == Decimal("0.000")
    assert result.rupture_level == "low"


@pytest.mark.parametrize(
    ("expiry_date", "forecast"),
    [
        (None, []),
        (
            REFERENCE_DATE + timedelta(days=10),
            [
                _forecast_week(
                    week_start=REFERENCE_DATE + timedelta(days=1),
                    quantity=35,
                )
            ],
        ),
    ],
)
def test_commercial_rupture_is_unknown_without_calculable_demand(
    expiry_date: date | None,
    forecast: list[dict[str, object]],
) -> None:
    result = calculate_commercial_shortage_risk(
        reference_date=REFERENCE_DATE,
        stock_line=100,
        line_expiry_date=expiry_date,
        forecast_weekly=forecast,
    )

    assert result.demand_until_expiry_qte is None
    assert result.rupture_level is None


def test_single_line_fully_consumed_before_expiry_has_zero_score() -> None:
    result = simulate_fefo_expiry(
        reference_date=REFERENCE_DATE,
        commercial_lines=[
            _commercial_line(
                1,
                stock=20,
                expiry_date=REFERENCE_DATE + timedelta(days=4),
            )
        ],
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=70,
            )
        ],
    )

    line = result.lines[0]
    assert line.remaining_at_expiry == Decimal("0.000")
    assert line.prevision_qte == Decimal("20.000")
    assert line.expiry_risk_score == Decimal("0.000000")
    assert line.expiry_risk_percent == Decimal("0.000")
    assert result.shortage_warning is True


def test_single_line_partially_remaining_at_expiry_has_positive_score() -> None:
    result = simulate_fefo_expiry(
        reference_date=REFERENCE_DATE,
        commercial_lines=[
            _commercial_line(
                1,
                stock=100,
                expiry_date=REFERENCE_DATE + timedelta(days=4),
            )
        ],
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=70,
            )
        ],
    )

    line = result.lines[0]
    assert line.remaining_at_expiry == Decimal("60.000")
    assert line.prevision_qte == Decimal("40.000")
    assert line.expiry_risk_score == Decimal("0.600000")
    assert line.expiry_risk_percent == Decimal("60.000")


def test_fefo_consumes_earliest_expiry_first_and_continues_into_next_line() -> None:
    result = simulate_fefo_expiry(
        reference_date=REFERENCE_DATE,
        commercial_lines=[
            _commercial_line(
                2,
                stock=100,
                expiry_date=REFERENCE_DATE + timedelta(days=10),
            ),
            _commercial_line(
                1,
                stock=20,
                expiry_date=REFERENCE_DATE + timedelta(days=2),
            ),
        ],
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=70,
            ),
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=8),
                quantity=70,
            ),
        ],
    )

    first = _line_by_id(result, 1)
    second = _line_by_id(result, 2)
    assert [line.line_id for line in result.lines] == [1, 2]
    assert first.remaining_at_expiry == Decimal("0.000")
    assert first.prevision_qte == Decimal("20.000")
    assert second.remaining_at_expiry == Decimal("20.000")
    assert second.prevision_qte == Decimal("80.000")
    assert result.deficit_quantity == Decimal("0.000")
    assert result.shortage_warning is False
    assert all(
        line.remaining_at_expiry is None or line.remaining_at_expiry >= 0
        for line in result.lines
    )


def test_expired_remaining_stock_is_removed_before_next_day_demand() -> None:
    result = simulate_fefo_expiry(
        reference_date=REFERENCE_DATE,
        commercial_lines=[
            _commercial_line(
                1,
                stock=100,
                expiry_date=REFERENCE_DATE + timedelta(days=1),
            ),
            _commercial_line(
                2,
                stock=50,
                expiry_date=REFERENCE_DATE + timedelta(days=3),
            ),
        ],
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=70,
            )
        ],
    )

    first = _line_by_id(result, 1)
    second = _line_by_id(result, 2)
    assert first.remaining_at_expiry == Decimal("90.000")
    assert second.remaining_at_expiry == Decimal("30.000")


def test_missing_expiry_returns_unknown_score() -> None:
    result = simulate_fefo_expiry(
        reference_date=REFERENCE_DATE,
        commercial_lines=[
            _commercial_line(1, stock=100, expiry_date=None)
        ],
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=70,
            )
        ],
    )

    line = result.lines[0]
    assert line.remaining_at_expiry is None
    assert line.prevision_qte is None
    assert line.expiry_risk_score is None
    assert line.expiry_risk_percent is None
    assert line.calculation_status == "missing_expiry"


def test_same_expiry_date_uses_commercial_id_as_deterministic_tie_break() -> None:
    expiry_date = REFERENCE_DATE + timedelta(days=1)
    result = simulate_fefo_expiry(
        reference_date=REFERENCE_DATE,
        commercial_lines=[
            _commercial_line(2, stock=10, expiry_date=expiry_date),
            _commercial_line(1, stock=10, expiry_date=expiry_date),
        ],
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=70,
            )
        ],
    )

    assert [line.line_id for line in result.lines] == [1, 2]
    assert _line_by_id(result, 1).remaining_at_expiry == Decimal("0.000")
    assert _line_by_id(result, 2).remaining_at_expiry == Decimal("10.000")


def test_expiry_beyond_forecast_horizon_uses_historical_fallback() -> None:
    expiry_date = REFERENCE_DATE + timedelta(days=10)
    result = simulate_fefo_expiry(
        reference_date=REFERENCE_DATE,
        commercial_lines=[
            _commercial_line(1, stock=100, expiry_date=expiry_date)
        ],
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=35,
            )
        ],
        fallback_average_daily_demand=2,
    )

    line = result.lines[0]
    assert line.calculation_status == "historical_fallback"
    assert line.remaining_at_expiry == Decimal("59.000")
    assert line.expiry_risk_score == Decimal("0.590000")


def test_expiry_beyond_forecast_horizon_without_fallback_is_unknown() -> None:
    result = simulate_fefo_expiry(
        reference_date=REFERENCE_DATE,
        commercial_lines=[
            _commercial_line(
                1,
                stock=100,
                expiry_date=REFERENCE_DATE + timedelta(days=10),
            )
        ],
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=35,
            )
        ],
    )

    line = result.lines[0]
    assert line.remaining_at_expiry is None
    assert line.prevision_qte is None
    assert line.expiry_risk_score is None
    assert line.calculation_status == "beyond_forecast_horizon"


def test_article_expiry_summary_uses_nearest_date_and_worst_score() -> None:
    simulation = simulate_fefo_expiry(
        reference_date=REFERENCE_DATE,
        commercial_lines=[
            _commercial_line(
                1,
                stock=100,
                expiry_date=REFERENCE_DATE + timedelta(days=4),
            ),
            _commercial_line(
                2,
                stock=100,
                expiry_date=REFERENCE_DATE + timedelta(days=6),
            ),
        ],
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=70,
            )
        ],
    )

    summary = summarize_article_expiry(simulation.lines)

    assert summary.nearest_expiry_date == REFERENCE_DATE + timedelta(days=4)
    assert summary.worst_expiry_risk_score == Decimal("0.800000")
    assert summary.worst_expiry_risk_percent == Decimal("80.000")
    assert summary.expiry_warning is True


def test_sequential_commercial_risk_uses_non_overlapping_prorated_intervals(
) -> None:
    result = simulate_sequential_commercial_risk(
        reference_date=REFERENCE_DATE,
        commercial_lines=[
            _commercial_line(
                2,
                stock=100,
                expiry_date=REFERENCE_DATE + timedelta(days=7),
            ),
            _commercial_line(
                1,
                stock=60,
                expiry_date=REFERENCE_DATE + timedelta(days=3),
            ),
        ],
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=70,
            )
        ],
    )

    first, second = result.lines
    assert [line.line_id for line in result.lines] == [1, 2]
    assert first.interval_forecast_qte == Decimal("30.000")
    assert first.demand_until_expiry_qte == Decimal("30.000")
    assert first.incoming_deficit_qte == Decimal("0.000")
    assert first.effective_stock_qte == Decimal("60.000")
    assert first.balance_qte == Decimal("30.000")
    assert first.rupture_level == "low"
    assert first.balance_percent == Decimal("50.000")
    assert second.interval_forecast_qte == Decimal("40.000")
    assert second.demand_until_expiry_qte == Decimal("70.000")
    assert second.incoming_deficit_qte == Decimal("0.000")
    assert second.balance_qte == Decimal("60.000")
    assert second.balance_percent == Decimal("60.000")
    assert result.final_deficit_qte == Decimal("0.000")
    assert result.parent_rupture_level == "low"
    assert result.parent_percent == Decimal("60.000")


def test_sequential_commercial_risk_carries_deficit_into_manque(
) -> None:
    result = simulate_sequential_commercial_risk(
        reference_date=REFERENCE_DATE,
        commercial_lines=[
            _commercial_line(
                1,
                stock=20,
                expiry_date=REFERENCE_DATE + timedelta(days=3),
            ),
            _commercial_line(
                2,
                stock=35,
                expiry_date=REFERENCE_DATE + timedelta(days=7),
            ),
        ],
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=70,
            )
        ],
    )

    first, second = result.lines
    assert first.interval_forecast_qte == Decimal("30.000")
    assert first.balance_qte == Decimal("-10.000")
    assert first.rupture_level == "high"
    assert first.manque_qte == Decimal("10.000")
    assert first.balance_percent == Decimal("0.000")
    assert second.interval_forecast_qte == Decimal("40.000")
    assert second.incoming_deficit_qte == Decimal("10.000")
    assert second.effective_stock_qte == Decimal("25.000")
    assert second.balance_qte == Decimal("-15.000")
    assert second.rupture_level == "high"
    assert second.manque_qte == Decimal("15.000")
    assert second.balance_percent == Decimal("0.000")
    assert result.final_deficit_qte == Decimal("15.000")
    assert result.parent_rupture_level == "high"
    assert result.parent_percent == Decimal("0.000")


def test_sequential_commercial_risk_exact_balance_is_medium() -> None:
    result = simulate_sequential_commercial_risk(
        reference_date=REFERENCE_DATE,
        commercial_lines=[
            _commercial_line(
                1,
                stock=40,
                expiry_date=REFERENCE_DATE + timedelta(days=4),
            ),
            _commercial_line(
                2,
                stock=30,
                expiry_date=REFERENCE_DATE + timedelta(days=7),
            ),
        ],
        forecast_weekly=[
            _forecast_week(
                week_start=REFERENCE_DATE + timedelta(days=1),
                quantity=70,
            )
        ],
    )

    assert result.lines[-1].balance_qte == Decimal("0.000")
    assert result.lines[-1].rupture_level == "medium"
    assert result.parent_rupture_level == "medium"
    assert result.parent_percent == Decimal("0.000")


def test_traditional_consumption_uses_cmm_over_full_calendar_span() -> None:
    rows = [
        {"date_consommation": date(2025, 1, 15), "qte": 60},
        {"date_consommation": date(2026, 4, 29), "qte": 100},
        {"date_consommation": date(2026, 4, 30), "qte": 1000},
        {"week_start": date(2026, 5, 4), "qte": 1000},
    ]

    result = calculate_traditional_consumption(
        reference_date=REFERENCE_DATE,
        consumption_rows=rows,
    )

    assert result.historical_months == 16
    assert result.cmm == Decimal("10.000")
    assert result.point_cmd_trad == Decimal("40.000")
    assert result.stock_min_trad == Decimal("120.000")
    assert result.stock_max_trad == Decimal("150.000")


def test_traditional_consumption_never_returns_negative_totals() -> None:
    result = calculate_traditional_consumption(
        reference_date=REFERENCE_DATE,
        consumption_rows=[
            {"date_consommation": REFERENCE_DATE, "qte": -50},
        ],
    )

    assert result.stock_min_trad == Decimal("0.000")
    assert result.stock_max_trad == Decimal("0.000")
    assert result.point_cmd_trad == Decimal("0.000")


def test_traditional_consumption_returns_zero_without_history() -> None:
    result = calculate_traditional_consumption(
        reference_date=REFERENCE_DATE,
        consumption_rows=[],
    )

    assert result.historical_months == 0
    assert result.cmm == Decimal("0.000")
    assert result.stock_min_trad == Decimal("0.000")
    assert result.stock_max_trad == Decimal("0.000")
    assert result.point_cmd_trad == Decimal("0.000")
