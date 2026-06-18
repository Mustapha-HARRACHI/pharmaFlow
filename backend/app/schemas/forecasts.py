from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel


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
    horizon_weeks: int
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
