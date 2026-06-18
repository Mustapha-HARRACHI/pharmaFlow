from __future__ import annotations

from math import isfinite

import pytest

from app.ml.forecasting import (
    ENSEMBLE_STRATEGY_BALANCED,
    MODEL_NAME_HW_ENSEMBLE,
    SEASONAL_PERIODS,
    choose_best_snaive_period,
    compute_forecast_metrics_for_tuning,
    forecast_holt_winters_ensemble,
    naive_forecast,
    seasonal_naive_forecast,
)


def _assert_safe_prediction(values: list[float], horizon: int) -> None:
    assert len(values) == horizon
    assert all(isinstance(value, float) for value in values)
    assert all(isfinite(value) for value in values)
    assert all(value >= 0 for value in values)


def test_naive_forecast_repeats_last_value() -> None:
    assert naive_forecast([1, 2, 3], 4) == [3.0, 3.0, 3.0, 3.0]


def test_naive_forecast_handles_empty_history() -> None:
    assert naive_forecast([], 3) == [0.0, 0.0, 0.0]


def test_seasonal_naive_forecast_repeats_last_season() -> None:
    history = list(range(1, 14))

    prediction = seasonal_naive_forecast(history, horizon=15, period=13)

    assert prediction == [
        1.0,
        2.0,
        3.0,
        4.0,
        5.0,
        6.0,
        7.0,
        8.0,
        9.0,
        10.0,
        11.0,
        12.0,
        13.0,
        1.0,
        2.0,
    ]


def test_seasonal_naive_forecast_falls_back_to_naive_for_short_history() -> None:
    assert seasonal_naive_forecast([1, 4, 2], horizon=4, period=13) == [
        2.0,
        2.0,
        2.0,
        2.0,
    ]


def test_choose_best_snaive_period_returns_supported_period() -> None:
    history = ([2, 5, 3, 4, 6, 1, 7, 2, 5, 4, 3, 6, 8] * 4)

    assert choose_best_snaive_period(history) in SEASONAL_PERIODS


def test_metrics_are_finite_for_zero_actual_series() -> None:
    metrics = compute_forecast_metrics_for_tuning(
        [0, 0, 0],
        [1, 2, 3],
        y_train=[0, 0, 0],
    )

    assert isfinite(metrics.wape)
    assert isfinite(metrics.bias)


def test_main_ensemble_returns_52_safe_predictions_by_default() -> None:
    result = forecast_holt_winters_ensemble([1, 2, 4, 3, 5, 2, 6])

    assert result.model_name == MODEL_NAME_HW_ENSEMBLE
    assert result.ensemble_strategy == ENSEMBLE_STRATEGY_BALANCED
    assert result.horizon == 52
    _assert_safe_prediction(result.y_pred, 52)


def test_main_ensemble_respects_custom_horizon_and_component_lengths() -> None:
    result = forecast_holt_winters_ensemble([1, 3, 2, 5, 4], horizon=4)

    assert result.horizon == 4
    for prediction in (
        result.y_pred,
        result.y_pred_hw_grid,
        result.y_pred_stl_holt,
        result.y_pred_naive,
        result.y_pred_snaive,
    ):
        _assert_safe_prediction(prediction, 4)


@pytest.mark.parametrize("history", [[], [0, 0, 0, 0]])
def test_empty_and_all_zero_history_return_zero_components(
    history: list[int],
) -> None:
    result = forecast_holt_winters_ensemble(history, horizon=6)

    for prediction in (
        result.y_pred,
        result.y_pred_hw_grid,
        result.y_pred_stl_holt,
        result.y_pred_naive,
        result.y_pred_snaive,
    ):
        assert prediction == [0.0] * 6


def test_constant_history_returns_stable_forecast() -> None:
    result = forecast_holt_winters_ensemble([7] * 20, horizon=8)

    assert result.y_pred == [7.0] * 8
    assert result.y_pred_hw_grid == [7.0] * 8
    assert result.y_pred_stl_holt == [7.0] * 8


def test_short_history_does_not_crash() -> None:
    result = forecast_holt_winters_ensemble([2, 5], horizon=5)

    _assert_safe_prediction(result.y_pred, 5)
    assert result.snaive_period == 13


def test_seasonal_history_exercises_hw_and_stl_candidates() -> None:
    season = [4, 6, 8, 10, 12, 9, 7, 5, 3, 2, 3, 5, 7]
    result = forecast_holt_winters_ensemble(season * 5, horizon=6)

    _assert_safe_prediction(result.y_pred, 6)
    assert result.hw_n_candidates > 0
    assert result.hw_n_success > 0
    assert result.stl_n_candidates > 0
    assert result.stl_n_success > 0


def test_negative_and_invalid_input_is_sanitized() -> None:
    result = forecast_holt_winters_ensemble(
        [-5, "invalid", None, float("nan"), float("inf"), "3.5"],
        horizon=7,
    )

    for prediction in (
        result.y_pred,
        result.y_pred_hw_grid,
        result.y_pred_stl_holt,
        result.y_pred_naive,
        result.y_pred_snaive,
    ):
        _assert_safe_prediction(prediction, 7)
    assert result.y_pred_naive == [3.5] * 7


def test_zero_horizon_returns_empty_component_predictions() -> None:
    result = forecast_holt_winters_ensemble([1, 2, 3], horizon=0)

    assert result.horizon == 0
    assert result.y_pred == []
    assert result.y_pred_hw_grid == []
    assert result.y_pred_stl_holt == []
    assert result.y_pred_naive == []
    assert result.y_pred_snaive == []


def test_negative_horizon_is_rejected() -> None:
    with pytest.raises(ValueError, match="non-negative integer"):
        forecast_holt_winters_ensemble([1, 2, 3], horizon=-1)
