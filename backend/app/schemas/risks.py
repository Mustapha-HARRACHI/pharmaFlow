from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel


RiskLevel = Literal["high", "medium", "low"]
RiskCoverageStatus = Literal["none", "partial", "complete"]
RiskCacheStatus = Literal["ready", "building", "empty", "stale", "error"]
RiskSortBy = Literal[
    "stock_securite",
    "point_cmd",
    "stock_total",
    "prevision_qte",
    "manque_qte",
    "nearest_expiry_date",
    "shortage_level",
    "expiry_percent",
]
RiskSortDirection = Literal["asc", "desc"]
ForecastStatus = Literal["cached", "generated"]
CoverageStatus = Literal["stockout", "beyond_horizon"]
ExpiryCalculationStatus = Literal[
    "forecast",
    "historical_fallback",
    "beyond_forecast_horizon",
    "missing_expiry",
]


class RiskForecastResponse(BaseModel):
    status: ForecastStatus
    model_name: str
    history_until_week_end: date
    forecast_end: date | None
    classe: str
    stock_securite: Decimal
    point_cmd: Decimal


class RiskShortageResponse(BaseModel):
    level: RiskLevel
    coverage_days: Decimal | None
    stockout_date: date | None
    coverage_status: CoverageStatus
    warning: bool


class RiskTraditionalResponse(BaseModel):
    stock_min_trad: Decimal
    stock_max_trad: Decimal
    point_cmd_trad: Decimal


class RiskExpirySummaryResponse(BaseModel):
    worst_score: Decimal | None
    worst_percent: Decimal | None
    warning: bool
    calculation_status: ExpiryCalculationStatus


class RiskCommercialLineResponse(BaseModel):
    idarticulo: int
    articulo: str
    lot: str | None
    depot_label: str | None
    stock_initial: Decimal
    expiry_date: date | None
    remaining_at_expiry: Decimal | None
    prevision_qte: Decimal | None
    demand_until_expiry_qte: Decimal | None
    interval_forecast_qte: Decimal | None
    incoming_deficit_qte: Decimal | None
    effective_stock_qte: Decimal | None
    balance_qte: Decimal | None
    manque_qte: Decimal | None
    rupture_level: RiskLevel | None
    shortage_level: str | None = None
    shortage_rank: int = 0
    expiry_risk_score: Decimal | None
    expiry_risk_percent: Decimal | None
    calculation_status: ExpiryCalculationStatus


class RiskArticleResponse(BaseModel):
    article_id: int
    nomenclature: str
    dci: str
    stock_total: Decimal
    prevision_qte: Decimal | None
    manque_qte: Decimal | None
    commercial_lines_count: int
    nearest_expiry_date: date | None
    forecast: RiskForecastResponse
    shortage: RiskShortageResponse
    traditional: RiskTraditionalResponse
    expiry: RiskExpirySummaryResponse
    commercial_lines: list[RiskCommercialLineResponse]


class RiskTableItemResponse(BaseModel):
    article_id: int
    nomenclature: str
    famille_code: int
    stock_total: Decimal
    prevision_qte: Decimal | None
    manque_qte: Decimal | None
    commercial_lines_count: int
    nearest_expiry_date: date | None
    risk_expiration_percentage: Decimal | None
    shortage_level: str
    shortage_rank: int
    safety_stock: Decimal
    reorder_point: Decimal
    stock_min_trad: Decimal | None
    stock_max_trad: Decimal | None
    point_cmd_trad: Decimal | None
    reference_date: date
    coverage_version: str
    computed_at: datetime
    commercial_lines: list[RiskCommercialLineResponse] = []


class RiskEvaluationResponse(BaseModel):
    reference_date: date | None
    page: int
    page_size: int
    total: int
    pages: int
    items: list[RiskTableItemResponse | RiskArticleResponse]
    cache_hits: int
    forecasts_generated: int
    skipped: int
    errors_count: int
    coverage_status: RiskCoverageStatus = "none"
    coverage_percent: int = 0
    forecastable_articles: int = 0
    cached_articles: int = 0
    risk_cached_articles: int = 0
    risk_cache_ready: bool = False
    risk_cache_count: int = 0
    risk_cache_status: RiskCacheStatus = "empty"
    risk_cache_error: str | None = None
    results_ready: bool = False
    message: str | None = None


class RiskCoverageStatusResponse(BaseModel):
    coverage_status: RiskCoverageStatus
    coverage_percent: int
    forecastable_articles: int
    cached_articles: int
    risk_cached_articles: int
    risk_cache_ready: bool
    risk_cache_count: int
    risk_cache_status: RiskCacheStatus
    risk_cache_error: str | None = None
    results_ready: bool
    running: bool
    has_articles: bool
    has_consumptions: bool
    message: str
