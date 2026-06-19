from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from math import isfinite
from typing import Sequence

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ml.forecasting import (
    ENSEMBLE_STRATEGY_BALANCED,
    MODEL_NAME_HW_ENSEMBLE,
    forecast_holt_winters_ensemble,
)
from app.models.prevision import Prevision
from app.repositories import article_repository, prevision_repository
from app.repositories.prevision_repository import ForecastRow
from app.schemas.forecasts import (
    ArticleForecastResponse,
    ForecastHorizonMode,
    ForecastHistoryPoint,
    ForecastParameters,
    ForecastWeeklyPoint,
)
from app.services.demand_analysis_service import (
    DEMAND_FAMILY_CODE,
    DemandAnalysis,
    analyze_demand,
)


FORECAST_HORIZON_WEEKS = 52
LEAD_TIME_WEEKS = 26
SAFETY_FACTOR = Decimal("1.65")
SIGMA_DELAY = Decimal("0")
DECIMAL_QUANTUM = Decimal("0.001")


class ForecastArticleNotFoundError(LookupError):
    pass


class ForecastEligibilityError(ValueError):
    pass


class ForecastExpiryDateUnavailableError(ForecastEligibilityError):
    pass


def _to_storage_decimal(value: Decimal | float | int) -> Decimal:
    decimal_value = Decimal(str(value))
    if not decimal_value.is_finite() or decimal_value < 0:
        decimal_value = Decimal("0")
    return decimal_value.quantize(DECIMAL_QUANTUM, rounding=ROUND_HALF_UP)


def _build_expected_forecast_rows(
    history_until_week_end: date,
    predicted_quantities: Sequence[Decimal | float | int],
) -> list[ForecastRow]:
    first_week_start = history_until_week_end + timedelta(days=1)
    return [
        ForecastRow(
            week_start=first_week_start + timedelta(weeks=index),
            week_end=first_week_start + timedelta(weeks=index, days=6),
            qte_prevue=_to_storage_decimal(quantity),
        )
        for index, quantity in enumerate(predicted_quantities)
    ]


def _calculate_stock_parameters(
    historical_quantities: Sequence[Decimal],
    forecast_quantities: Sequence[Decimal],
) -> tuple[Decimal, Decimal]:
    # Sample standard deviation (n - 1) is used when at least two completed
    # historical weeks exist. A single historical week has zero variability.
    historical = [Decimal(str(quantity)) for quantity in historical_quantities]
    if len(historical) >= 2:
        historical_mean = sum(historical, Decimal("0")) / Decimal(len(historical))
        variance = sum(
            (quantity - historical_mean) ** 2
            for quantity in historical
        ) / Decimal(len(historical) - 1)
        std_weekly_consumption = variance.sqrt()
    else:
        std_weekly_consumption = Decimal("0")

    stock_securite = (
        SAFETY_FACTOR
        * std_weekly_consumption
        * Decimal(LEAD_TIME_WEEKS).sqrt()
    )
    lead_time_forecast = [
        Decimal(str(quantity))
        for quantity in forecast_quantities[:LEAD_TIME_WEEKS]
    ]
    mean_forecast = (
        sum(lead_time_forecast, Decimal("0")) / Decimal(len(lead_time_forecast))
        if lead_time_forecast
        else Decimal("0")
    )
    point_cmd = stock_securite + (mean_forecast * Decimal(LEAD_TIME_WEEKS))
    return (
        _to_storage_decimal(stock_securite),
        _to_storage_decimal(point_cmd),
    )


def _validate_eligibility(
    famille_code: int,
    demand_analysis: DemandAnalysis,
) -> None:
    if famille_code != DEMAND_FAMILY_CODE:
        raise ForecastEligibilityError(
            "La prévision est disponible uniquement pour les articles de la famille 900."
        )
    if not demand_analysis.can_forecast:
        raise ForecastEligibilityError(
            "Au moins 5 semaines de consommation positive sont requises pour calculer une prévision."
        )
    if (
        demand_analysis.demand_class is None
        or demand_analysis.adi is None
        or demand_analysis.cv2 is None
    ):
        raise ForecastEligibilityError(
            "Le profil de demande de cet article ne peut pas être calculé."
        )


def _build_response(
    *,
    article_id: int,
    demand_analysis: DemandAnalysis,
    source_consumption_count: int,
    source_consumption_total_qte: Decimal,
    history_until_week_end: date,
    horizon_mode: ForecastHorizonMode,
    reference_date: date,
    latest_expiry_date: date | None,
    target_date: date | None,
    forecast_rows: Sequence[Prevision],
    from_cache: bool,
) -> ArticleForecastResponse:
    first_forecast = forecast_rows[0]
    return ArticleForecastResponse(
        article_id=article_id,
        model_name=MODEL_NAME_HW_ENSEMBLE,
        ensemble_strategy=ENSEMBLE_STRATEGY_BALANCED,
        horizon_mode=horizon_mode,
        horizon_weeks=len(forecast_rows),
        reference_date=reference_date,
        latest_expiry_date=latest_expiry_date,
        target_date=target_date,
        forecast_until_week_end=forecast_rows[-1].week_end,
        from_cache=from_cache,
        classe=demand_analysis.demand_class,
        adi=demand_analysis.adi,
        cv2=demand_analysis.cv2,
        positive_weeks=demand_analysis.positive_weeks,
        history_until_week_end=history_until_week_end,
        source_consumption_count=source_consumption_count,
        source_consumption_total_qte=source_consumption_total_qte,
        stock_securite=first_forecast.stock_securite,
        point_cmd=first_forecast.point_cmd,
        parameters=ForecastParameters(
            lead_time_weeks=LEAD_TIME_WEEKS,
            safety_factor=SAFETY_FACTOR,
            sigma_delay=SIGMA_DELAY,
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
            for row in forecast_rows
        ],
    )


def forecast_article(
    db: Session,
    id_article: int,
    *,
    horizon_mode: ForecastHorizonMode = "next_year",
) -> ArticleForecastResponse:
    article = article_repository.get_article_by_id(db, id_article)
    if article is None:
        raise ForecastArticleNotFoundError("Article introuvable.")

    consumptions = article_repository.list_consumptions_for_article_identity(
        db,
        famille_code=article.famille_code,
        nomenclature=article.nomenclature,
    )
    demand_analysis = analyze_demand(article.famille_code, consumptions)
    _validate_eligibility(article.famille_code, demand_analysis)

    history_until_week_end = demand_analysis.weekly_series[-1].week_end
    source_consumption_count = len(consumptions)
    source_consumption_total_qte = sum(
        (Decimal(str(row.qte or 0)) for row in consumptions),
        Decimal("0"),
    )
    reference_date = max(
        row.date_consommation
        for row in consumptions
    )
    latest_expiry_date = article_repository.get_latest_commercial_expiry_date(
        db,
        id_article,
    )
    first_forecast_week_start = history_until_week_end + timedelta(days=1)
    target_date: date | None = None
    horizon_weeks = FORECAST_HORIZON_WEEKS
    if horizon_mode == "expiry_date":
        if latest_expiry_date is None:
            raise ForecastExpiryDateUnavailableError(
                "Aucune date de péremption n’est disponible pour cet article."
            )
        minimum_target_date = _add_calendar_year(reference_date)
        target_date = max(minimum_target_date, latest_expiry_date)
        horizon_weeks = max(
            FORECAST_HORIZON_WEEKS,
            _weeks_through_target(
                first_forecast_week_start=first_forecast_week_start,
                target_date=target_date,
            ),
        )

    expected_week_starts = [
        first_forecast_week_start + timedelta(weeks=index)
        for index in range(horizon_weeks)
    ]

    cached_rows = prevision_repository.get_valid_cached_previsions(
        db,
        id_article=id_article,
        model_name=MODEL_NAME_HW_ENSEMBLE,
        history_until_week_end=history_until_week_end,
        source_consumption_count=source_consumption_count,
        source_consumption_total_qte=source_consumption_total_qte,
        expected_week_starts=expected_week_starts,
    )
    if cached_rows:
        return _build_response(
            article_id=id_article,
            demand_analysis=demand_analysis,
            source_consumption_count=source_consumption_count,
            source_consumption_total_qte=source_consumption_total_qte,
            history_until_week_end=history_until_week_end,
            horizon_mode=horizon_mode,
            reference_date=reference_date,
            latest_expiry_date=latest_expiry_date,
            target_date=target_date,
            forecast_rows=cached_rows,
            from_cache=True,
        )

    model_result = forecast_holt_winters_ensemble(
        [week.quantity for week in demand_analysis.weekly_series],
        horizon=horizon_weeks,
    )
    if (
        len(model_result.y_pred) != horizon_weeks
        or any(not isfinite(value) or value < 0 for value in model_result.y_pred)
    ):
        raise RuntimeError("Le modèle de prévision a retourné un résultat invalide.")

    rows_to_save = _build_expected_forecast_rows(
        history_until_week_end,
        model_result.y_pred,
    )
    stock_securite, point_cmd = _calculate_stock_parameters(
        [week.quantity for week in demand_analysis.weekly_series],
        model_result.y_pred,
    )
    existing_rows = prevision_repository.list_previsions_by_source_signature(
        db,
        id_article=id_article,
        model_name=MODEL_NAME_HW_ENSEMBLE,
        history_until_week_end=history_until_week_end,
        source_consumption_count=source_consumption_count,
        source_consumption_total_qte=source_consumption_total_qte,
    )
    existing_week_starts = {
        row.week_start
        for row in existing_rows
    }
    missing_rows = [
        row
        for row in rows_to_save
        if row.week_start not in existing_week_starts
    ]
    if not missing_rows:
        existing_requested_rows = (
            prevision_repository.get_valid_cached_previsions(
                db,
                id_article=id_article,
                model_name=MODEL_NAME_HW_ENSEMBLE,
                history_until_week_end=history_until_week_end,
                source_consumption_count=source_consumption_count,
                source_consumption_total_qte=source_consumption_total_qte,
                expected_week_starts=expected_week_starts,
            )
        )
        if existing_requested_rows:
            return _build_response(
                article_id=id_article,
                demand_analysis=demand_analysis,
                source_consumption_count=source_consumption_count,
                source_consumption_total_qte=source_consumption_total_qte,
                history_until_week_end=history_until_week_end,
                horizon_mode=horizon_mode,
                reference_date=reference_date,
                latest_expiry_date=latest_expiry_date,
                target_date=target_date,
                forecast_rows=existing_requested_rows,
                from_cache=True,
            )

    try:
        if missing_rows:
            prevision_repository.save_previsions(
                db,
                id_article=id_article,
                model_name=MODEL_NAME_HW_ENSEMBLE,
                classe=demand_analysis.demand_class,
                history_until_week_end=history_until_week_end,
                source_consumption_count=source_consumption_count,
                source_consumption_total_qte=source_consumption_total_qte,
                stock_securite=stock_securite,
                point_cmd=point_cmd,
                forecast_rows=missing_rows,
            )
            db.commit()
    except IntegrityError:
        db.rollback()
        concurrent_rows = prevision_repository.get_valid_cached_previsions(
            db,
            id_article=id_article,
            model_name=MODEL_NAME_HW_ENSEMBLE,
            history_until_week_end=history_until_week_end,
            source_consumption_count=source_consumption_count,
            source_consumption_total_qte=source_consumption_total_qte,
            expected_week_starts=expected_week_starts,
        )
        if not concurrent_rows:
            raise
        return _build_response(
            article_id=id_article,
            demand_analysis=demand_analysis,
            source_consumption_count=source_consumption_count,
            source_consumption_total_qte=source_consumption_total_qte,
            history_until_week_end=history_until_week_end,
            horizon_mode=horizon_mode,
            reference_date=reference_date,
            latest_expiry_date=latest_expiry_date,
            target_date=target_date,
            forecast_rows=concurrent_rows,
            from_cache=True,
        )
    except Exception:
        db.rollback()
        raise

    saved_rows = prevision_repository.get_valid_cached_previsions(
        db,
        id_article=id_article,
        model_name=MODEL_NAME_HW_ENSEMBLE,
        history_until_week_end=history_until_week_end,
        source_consumption_count=source_consumption_count,
        source_consumption_total_qte=source_consumption_total_qte,
        expected_week_starts=expected_week_starts,
    )
    if not saved_rows:
        raise RuntimeError("Les prévisions demandées n’ont pas pu être enregistrées.")

    return _build_response(
        article_id=id_article,
        demand_analysis=demand_analysis,
        source_consumption_count=source_consumption_count,
        source_consumption_total_qte=source_consumption_total_qte,
        history_until_week_end=history_until_week_end,
        horizon_mode=horizon_mode,
        reference_date=reference_date,
        latest_expiry_date=latest_expiry_date,
        target_date=target_date,
        forecast_rows=saved_rows,
        from_cache=False,
    )


def _add_calendar_year(value: date) -> date:
    try:
        return value.replace(year=value.year + 1)
    except ValueError:
        return value.replace(year=value.year + 1, day=28)


def _weeks_through_target(
    *,
    first_forecast_week_start: date,
    target_date: date,
) -> int:
    if target_date < first_forecast_week_start:
        return 1
    return ((target_date - first_forecast_week_start).days // 7) + 1
