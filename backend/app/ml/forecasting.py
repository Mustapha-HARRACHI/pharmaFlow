from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from math import isfinite
from typing import Literal, Sequence
import warnings

import numpy as np

try:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing, Holt
    from statsmodels.tsa.seasonal import STL
except ImportError:  # pragma: no cover - exercised only in an incomplete runtime image.
    ExponentialSmoothing = None
    Holt = None
    STL = None


MODEL_NAME_HW_ENSEMBLE = "holt_winters_ensemble_v1"
ENSEMBLE_STRATEGY_BALANCED = "ensemble_balanced_v1"
DEFAULT_HORIZON = 52
DEFAULT_TUNE_HORIZON = 12
DEFAULT_SNAIVE_PERIOD = 13
SEASONAL_PERIODS = (13, 26, 52)

NumericValue = int | float | Decimal | str | None
TrendType = Literal["add"] | None
SeasonalType = Literal["add"] | None


@dataclass(frozen=True)
class ForecastMetrics:
    wape: float
    bias: float


@dataclass(frozen=True)
class HoltWintersConfig:
    trend: TrendType = "add"
    seasonal: SeasonalType = None
    seasonal_periods: int | None = None
    damped_trend: bool = True
    initialization_method: str = "estimated"
    remove_bias: bool = True


@dataclass(frozen=True)
class HoltWintersSelection:
    config: HoltWintersConfig
    score: float | None
    n_candidates: int
    n_success: int
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class StlSelection:
    period: int
    score: float | None
    n_candidates: int
    n_success: int
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ComponentForecast:
    y_pred: list[float]
    variant: str
    score_internal: float | None
    n_candidates: int
    n_success: int
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ForecastResult:
    model_name: str
    horizon: int
    ensemble_strategy: str
    y_pred: list[float]
    y_pred_hw_grid: list[float]
    y_pred_stl_holt: list[float]
    y_pred_naive: list[float]
    y_pred_snaive: list[float]
    snaive_period: int
    hw_variant: str
    stl_variant: str
    hw_score_internal: float | None
    stl_score_internal: float | None
    hw_n_candidates: int
    hw_n_success: int
    stl_n_candidates: int
    stl_n_success: int
    warnings: list[str]


def _validate_horizon(horizon: int) -> int:
    try:
        normalized = int(horizon)
    except (TypeError, ValueError) as exc:
        raise ValueError("Forecast horizon must be a non-negative integer.") from exc
    if normalized < 0:
        raise ValueError("Forecast horizon must be a non-negative integer.")
    return normalized


def _sanitize_series(values: Sequence[NumericValue] | np.ndarray) -> np.ndarray:
    sanitized: list[float] = []
    for value in values:
        try:
            numeric = float(value)
        except (TypeError, ValueError, OverflowError):
            numeric = 0.0
        if not isfinite(numeric):
            numeric = 0.0
        sanitized.append(max(0.0, numeric))
    return np.asarray(sanitized, dtype=float)


def _safe_prediction_list(
    values: Sequence[NumericValue] | np.ndarray,
    horizon: int,
    *,
    fallback_value: float = 0.0,
) -> list[float]:
    safe_horizon = _validate_horizon(horizon)
    if safe_horizon == 0:
        return []

    prediction = _sanitize_series(values)
    safe_fallback = max(0.0, fallback_value) if isfinite(fallback_value) else 0.0
    if prediction.size < safe_horizon:
        prediction = np.pad(
            prediction,
            (0, safe_horizon - prediction.size),
            constant_values=safe_fallback,
        )
    elif prediction.size > safe_horizon:
        prediction = prediction[:safe_horizon]
    return prediction.astype(float).tolist()


def _last_value(history: np.ndarray) -> float:
    return float(history[-1]) if history.size else 0.0


def _is_constant(history: np.ndarray) -> bool:
    return history.size > 0 and bool(np.allclose(history, history[0]))


def _tuning_score(metrics: ForecastMetrics) -> float:
    return metrics.wape + (0.25 * abs(metrics.bias))


def compute_forecast_metrics_for_tuning(
    y_true: Sequence[NumericValue] | np.ndarray,
    y_pred: Sequence[NumericValue] | np.ndarray,
    y_train: Sequence[NumericValue] | np.ndarray | None = None,
) -> ForecastMetrics:
    actual = _sanitize_series(y_true)
    predicted = _sanitize_series(y_pred)
    common_length = min(actual.size, predicted.size)
    if common_length == 0:
        return ForecastMetrics(wape=0.0, bias=0.0)

    actual = actual[:common_length]
    predicted = predicted[:common_length]
    errors = predicted - actual
    denominator = float(np.sum(np.abs(actual)))
    if denominator <= np.finfo(float).eps:
        training = _sanitize_series(y_train) if y_train is not None else np.asarray([])
        denominator = max(float(np.sum(np.abs(training))), 1.0)

    wape = float(np.sum(np.abs(errors)) / denominator)
    bias = float(np.sum(errors) / denominator)
    return ForecastMetrics(
        wape=wape if isfinite(wape) else 0.0,
        bias=bias if isfinite(bias) else 0.0,
    )


def naive_forecast(
    y_train: Sequence[NumericValue] | np.ndarray,
    horizon: int,
) -> list[float]:
    safe_horizon = _validate_horizon(horizon)
    history = _sanitize_series(y_train)
    return [max(0.0, _last_value(history))] * safe_horizon


def seasonal_naive_forecast(
    y_train: Sequence[NumericValue] | np.ndarray,
    horizon: int,
    period: int,
) -> list[float]:
    safe_horizon = _validate_horizon(horizon)
    history = _sanitize_series(y_train)
    try:
        safe_period = int(period)
    except (TypeError, ValueError):
        safe_period = 0
    if safe_period <= 0 or history.size < safe_period:
        return naive_forecast(history, safe_horizon)

    last_season = history[-safe_period:]
    repeats = int(np.ceil(safe_horizon / safe_period)) if safe_horizon else 0
    prediction = np.tile(last_season, repeats)[:safe_horizon]
    return _safe_prediction_list(
        prediction,
        safe_horizon,
        fallback_value=_last_value(history),
    )


def choose_best_snaive_period(
    y_train: Sequence[NumericValue] | np.ndarray,
    tune_horizon: int = DEFAULT_TUNE_HORIZON,
    periods: Sequence[int] = SEASONAL_PERIODS,
) -> int:
    history = _sanitize_series(y_train)
    safe_periods = tuple(int(period) for period in periods if int(period) > 0)
    fallback_period = (
        DEFAULT_SNAIVE_PERIOD
        if DEFAULT_SNAIVE_PERIOD in safe_periods
        else (safe_periods[0] if safe_periods else DEFAULT_SNAIVE_PERIOD)
    )
    safe_tune_horizon = max(1, int(tune_horizon))
    if history.size <= safe_tune_horizon:
        return fallback_period

    tuning_train = history[:-safe_tune_horizon]
    tuning_actual = history[-safe_tune_horizon:]
    best_period = fallback_period
    best_score = float("inf")

    for period in safe_periods:
        if tuning_train.size < period:
            continue
        prediction = seasonal_naive_forecast(
            tuning_train,
            safe_tune_horizon,
            period,
        )
        score = _tuning_score(
            compute_forecast_metrics_for_tuning(
                tuning_actual,
                prediction,
                tuning_train,
            )
        )
        if score < best_score:
            best_score = score
            best_period = period
    return best_period


def config_to_name(config: HoltWintersConfig) -> str:
    trend = config.trend or "none"
    seasonal = config.seasonal or "none"
    period = config.seasonal_periods or "none"
    damped = "damped" if config.damped_trend and config.trend else "not_damped"
    return f"trend={trend}|seasonal={seasonal}|period={period}|{damped}"


def build_hw_minigrid(
    y_train: Sequence[NumericValue] | np.ndarray,
    periods: Sequence[int] = SEASONAL_PERIODS,
) -> list[HoltWintersConfig]:
    history = _sanitize_series(y_train)
    configs = [
        HoltWintersConfig(trend=None, damped_trend=False),
        HoltWintersConfig(trend="add", damped_trend=False),
        HoltWintersConfig(),
    ]
    for period in periods:
        safe_period = int(period)
        if safe_period > 0 and history.size >= 2 * safe_period:
            configs.extend(
                [
                    HoltWintersConfig(
                        trend=None,
                        seasonal="add",
                        seasonal_periods=safe_period,
                        damped_trend=False,
                    ),
                    HoltWintersConfig(
                        trend="add",
                        seasonal="add",
                        seasonal_periods=safe_period,
                        damped_trend=True,
                    ),
                ]
            )
    return configs


def _fit_hw_forecast(
    history: np.ndarray,
    horizon: int,
    config: HoltWintersConfig,
) -> list[float]:
    if ExponentialSmoothing is None:
        raise RuntimeError("statsmodels is not installed.")
    if history.size < 2:
        raise ValueError("At least two observations are required for Holt-Winters.")
    if (
        config.seasonal is not None
        and config.seasonal_periods is not None
        and history.size < 2 * config.seasonal_periods
    ):
        raise ValueError("At least two complete seasonal cycles are required.")

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = ExponentialSmoothing(
            history,
            trend=config.trend,
            damped_trend=config.damped_trend if config.trend else False,
            seasonal=config.seasonal,
            seasonal_periods=config.seasonal_periods if config.seasonal else None,
            initialization_method=config.initialization_method,
        )
        fitted = model.fit(
            optimized=True,
            remove_bias=config.remove_bias,
        )
        prediction = fitted.forecast(horizon)
    return _safe_prediction_list(
        prediction,
        horizon,
        fallback_value=_last_value(history),
    )


def hw_forecast_with_config(
    y_train: Sequence[NumericValue] | np.ndarray,
    horizon: int,
    config: HoltWintersConfig,
) -> list[float]:
    safe_horizon = _validate_horizon(horizon)
    history = _sanitize_series(y_train)
    if history.size == 0 or not np.any(history):
        return [0.0] * safe_horizon
    if _is_constant(history):
        return [_last_value(history)] * safe_horizon
    try:
        return _fit_hw_forecast(history, safe_horizon, config)
    except Exception:
        return naive_forecast(history, safe_horizon)


def choose_best_hw_config_minigrid(
    y_train: Sequence[NumericValue] | np.ndarray,
    tune_horizon: int = DEFAULT_TUNE_HORIZON,
) -> HoltWintersSelection:
    history = _sanitize_series(y_train)
    default_config = HoltWintersConfig()
    safe_tune_horizon = max(1, int(tune_horizon))
    if history.size <= safe_tune_horizon + 1 or _is_constant(history):
        return HoltWintersSelection(
            config=default_config,
            score=None,
            n_candidates=0,
            n_success=0,
        )

    tuning_train = history[:-safe_tune_horizon]
    tuning_actual = history[-safe_tune_horizon:]
    configs = build_hw_minigrid(tuning_train)
    best_config = default_config
    best_score = float("inf")
    n_success = 0
    warning_messages: list[str] = []

    for config in configs:
        try:
            prediction = _fit_hw_forecast(
                tuning_train,
                safe_tune_horizon,
                config,
            )
        except Exception as exc:
            warning_messages.append(
                f"Holt-Winters tuning failed for {config_to_name(config)}: "
                f"{type(exc).__name__}"
            )
            continue
        n_success += 1
        score = _tuning_score(
            compute_forecast_metrics_for_tuning(
                tuning_actual,
                prediction,
                tuning_train,
            )
        )
        if score < best_score:
            best_score = score
            best_config = config

    return HoltWintersSelection(
        config=best_config,
        score=best_score if n_success else None,
        n_candidates=len(configs),
        n_success=n_success,
        warnings=tuple(warning_messages),
    )


def forecast_hw_minigrid(
    y_train: Sequence[NumericValue] | np.ndarray,
    horizon: int = DEFAULT_HORIZON,
) -> ComponentForecast:
    safe_horizon = _validate_horizon(horizon)
    history = _sanitize_series(y_train)
    selection = choose_best_hw_config_minigrid(history)
    prediction = hw_forecast_with_config(
        history,
        safe_horizon,
        selection.config,
    )
    return ComponentForecast(
        y_pred=prediction,
        variant=config_to_name(selection.config),
        score_internal=selection.score,
        n_candidates=selection.n_candidates,
        n_success=selection.n_success,
        warnings=selection.warnings,
    )


def _fit_holt_forecast(history: np.ndarray, horizon: int) -> list[float]:
    if Holt is None:
        raise RuntimeError("statsmodels is not installed.")
    if history.size < 2:
        raise ValueError("At least two observations are required for Holt.")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fitted = Holt(
            history,
            damped_trend=True,
            initialization_method="estimated",
        ).fit(optimized=True)
        prediction = fitted.forecast(horizon)
    return _safe_prediction_list(
        prediction,
        horizon,
        fallback_value=_last_value(history),
    )


def holt_forecast_simple(
    y_train: Sequence[NumericValue] | np.ndarray,
    horizon: int,
) -> list[float]:
    safe_horizon = _validate_horizon(horizon)
    history = _sanitize_series(y_train)
    if history.size == 0 or not np.any(history):
        return [0.0] * safe_horizon
    if history.size == 1 or _is_constant(history):
        return naive_forecast(history, safe_horizon)
    try:
        return _fit_holt_forecast(history, safe_horizon)
    except Exception:
        return naive_forecast(history, safe_horizon)


def _fit_stl_holt_forecast(
    history: np.ndarray,
    horizon: int,
    period: int,
) -> list[float]:
    if STL is None:
        raise RuntimeError("statsmodels is not installed.")
    if history.size < 2 * period:
        raise ValueError("At least two complete seasonal cycles are required.")

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        decomposition = STL(history, period=period, robust=True).fit()
    trend_prediction = _fit_holt_forecast(
        np.asarray(decomposition.trend, dtype=float),
        horizon,
    )
    seasonal_pattern = np.asarray(decomposition.seasonal[-period:], dtype=float)
    repeats = int(np.ceil(horizon / period)) if horizon else 0
    seasonal_prediction = np.tile(seasonal_pattern, repeats)[:horizon]
    combined = np.asarray(trend_prediction) + seasonal_prediction
    return _safe_prediction_list(
        combined,
        horizon,
        fallback_value=_last_value(history),
    )


def stl_holt_forecast_one_article(
    y_train: Sequence[NumericValue] | np.ndarray,
    horizon: int,
    period: int,
) -> list[float]:
    safe_horizon = _validate_horizon(horizon)
    history = _sanitize_series(y_train)
    try:
        safe_period = int(period)
    except (TypeError, ValueError):
        safe_period = 0
    if safe_period <= 1 or history.size < 2 * safe_period:
        return holt_forecast_simple(history, safe_horizon)
    if not np.any(history) or _is_constant(history):
        return naive_forecast(history, safe_horizon)
    try:
        return _fit_stl_holt_forecast(history, safe_horizon, safe_period)
    except Exception:
        return holt_forecast_simple(history, safe_horizon)


def choose_best_stl_period(
    y_train: Sequence[NumericValue] | np.ndarray,
    tune_horizon: int = DEFAULT_TUNE_HORIZON,
    periods: Sequence[int] = SEASONAL_PERIODS,
) -> StlSelection:
    history = _sanitize_series(y_train)
    safe_tune_horizon = max(1, int(tune_horizon))
    safe_periods = tuple(int(period) for period in periods if int(period) > 1)
    fallback_period = (
        DEFAULT_SNAIVE_PERIOD
        if DEFAULT_SNAIVE_PERIOD in safe_periods
        else (safe_periods[0] if safe_periods else DEFAULT_SNAIVE_PERIOD)
    )
    if history.size <= safe_tune_horizon + 1 or _is_constant(history):
        return StlSelection(
            period=fallback_period,
            score=None,
            n_candidates=0,
            n_success=0,
        )

    tuning_train = history[:-safe_tune_horizon]
    tuning_actual = history[-safe_tune_horizon:]
    candidates = [
        period
        for period in safe_periods
        if tuning_train.size >= 2 * period
    ]
    best_period = fallback_period
    best_score = float("inf")
    n_success = 0
    warning_messages: list[str] = []

    for period in candidates:
        try:
            prediction = _fit_stl_holt_forecast(
                tuning_train,
                safe_tune_horizon,
                period,
            )
        except Exception as exc:
            warning_messages.append(
                f"STL+Holt tuning failed for period={period}: "
                f"{type(exc).__name__}"
            )
            continue
        n_success += 1
        score = _tuning_score(
            compute_forecast_metrics_for_tuning(
                tuning_actual,
                prediction,
                tuning_train,
            )
        )
        if score < best_score:
            best_score = score
            best_period = period

    return StlSelection(
        period=best_period,
        score=best_score if n_success else None,
        n_candidates=len(candidates),
        n_success=n_success,
        warnings=tuple(warning_messages),
    )


def forecast_stl_holt(
    y_train: Sequence[NumericValue] | np.ndarray,
    horizon: int = DEFAULT_HORIZON,
) -> ComponentForecast:
    safe_horizon = _validate_horizon(horizon)
    history = _sanitize_series(y_train)
    selection = choose_best_stl_period(history)
    enough_history = history.size >= 2 * selection.period
    prediction = stl_holt_forecast_one_article(
        history,
        safe_horizon,
        selection.period,
    )
    variant = (
        f"stl_period={selection.period}+holt"
        if enough_history
        else "holt_simple_fallback"
    )
    return ComponentForecast(
        y_pred=prediction,
        variant=variant,
        score_internal=selection.score,
        n_candidates=selection.n_candidates,
        n_success=selection.n_success,
        warnings=selection.warnings,
    )


def _shortcut_result(
    history: np.ndarray,
    horizon: int,
    *,
    variant: str,
) -> ForecastResult:
    value = _last_value(history) if history.size else 0.0
    prediction = [value] * horizon
    return ForecastResult(
        model_name=MODEL_NAME_HW_ENSEMBLE,
        horizon=horizon,
        ensemble_strategy=ENSEMBLE_STRATEGY_BALANCED,
        y_pred=prediction.copy(),
        y_pred_hw_grid=prediction.copy(),
        y_pred_stl_holt=prediction.copy(),
        y_pred_naive=prediction.copy(),
        y_pred_snaive=prediction.copy(),
        snaive_period=DEFAULT_SNAIVE_PERIOD,
        hw_variant=variant,
        stl_variant=variant,
        hw_score_internal=None,
        stl_score_internal=None,
        hw_n_candidates=0,
        hw_n_success=0,
        stl_n_candidates=0,
        stl_n_success=0,
        warnings=[],
    )


def forecast_holt_winters_ensemble(
    y_train: Sequence[NumericValue] | np.ndarray,
    horizon: int = DEFAULT_HORIZON,
) -> ForecastResult:
    safe_horizon = _validate_horizon(horizon)
    history = _sanitize_series(y_train)
    if history.size == 0 or not np.any(history):
        return _shortcut_result(history, safe_horizon, variant="zero_history")
    if _is_constant(history):
        return _shortcut_result(history, safe_horizon, variant="constant_history")

    naive_prediction = naive_forecast(history, safe_horizon)
    snaive_period = choose_best_snaive_period(history)
    snaive_prediction = seasonal_naive_forecast(
        history,
        safe_horizon,
        snaive_period,
    )
    hw_result = forecast_hw_minigrid(history, safe_horizon)
    stl_result = forecast_stl_holt(history, safe_horizon)

    ensemble = (
        0.50 * np.asarray(hw_result.y_pred, dtype=float)
        + 0.25 * np.asarray(stl_result.y_pred, dtype=float)
        + 0.15 * np.asarray(snaive_prediction, dtype=float)
        + 0.10 * np.asarray(naive_prediction, dtype=float)
    )
    final_prediction = _safe_prediction_list(
        ensemble,
        safe_horizon,
        fallback_value=_last_value(history),
    )

    return ForecastResult(
        model_name=MODEL_NAME_HW_ENSEMBLE,
        horizon=safe_horizon,
        ensemble_strategy=ENSEMBLE_STRATEGY_BALANCED,
        y_pred=final_prediction,
        y_pred_hw_grid=hw_result.y_pred,
        y_pred_stl_holt=stl_result.y_pred,
        y_pred_naive=naive_prediction,
        y_pred_snaive=snaive_prediction,
        snaive_period=snaive_period,
        hw_variant=hw_result.variant,
        stl_variant=stl_result.variant,
        hw_score_internal=hw_result.score_internal,
        stl_score_internal=stl_result.score_internal,
        hw_n_candidates=hw_result.n_candidates,
        hw_n_success=hw_result.n_success,
        stl_n_candidates=stl_result.n_candidates,
        stl_n_success=stl_result.n_success,
        warnings=[*hw_result.warnings, *stl_result.warnings],
    )
