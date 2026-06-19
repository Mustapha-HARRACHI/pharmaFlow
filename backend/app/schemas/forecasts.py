from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel


ForecastHorizonMode = Literal["next_year", "expiry_date"]


class ForecastParameters(BaseModel):
    lead_time_weeks: int
    safety_factor: Decimal
    sigma_delay: Decimal


class ForecastHistoryPoint(BaseModel):
    week_start: date
    week_end: date
    qte: Decimal


class ForecastWeeklyPoint(BaseModel):
    week_start: date
    week_end: date
    qte_prevue: Decimal


class ArticleForecastResponse(BaseModel):
    article_id: int
    model_name: str
    ensemble_strategy: str
    horizon_mode: ForecastHorizonMode
    horizon_weeks: int
    reference_date: date
    latest_expiry_date: date | None
    target_date: date | None
    forecast_until_week_end: date
    from_cache: bool
    classe: str
    adi: float
    cv2: float
    positive_weeks: int
    history_until_week_end: date
    source_consumption_count: int
    source_consumption_total_qte: Decimal
    stock_securite: Decimal
    point_cmd: Decimal
    parameters: ForecastParameters
    history_weekly: list[ForecastHistoryPoint]
    forecast_weekly: list[ForecastWeeklyPoint]
