from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel


RiskCoverage = Literal["none", "partial", "complete"]
RiskLevel = Literal["high", "medium", "low"]
DashboardDetailKind = Literal[
    "shortage_high",
    "shortage_medium",
    "shortage_low",
    "expiry_high",
    "expiry_medium",
    "expiry_low",
    "expiry_unknown",
    "expired_or_due",
    "less_30_days",
    "between_30_90_days",
    "more_90_days",
    "missing_expiry",
]


class DashboardStatus(BaseModel):
    risk_coverage: RiskCoverage
    forecast_generation_triggered: bool = False


class DashboardInventory(BaseModel):
    total_articles: int
    family_900_articles: int
    commercial_lines: int
    unlinked_commercial_lines: int
    stock_total: Decimal
    stock_value_total: Decimal


class DashboardConsumption(BaseModel):
    total_quantity: Decimal
    last_12_months_quantity: Decimal
    historical_value: Decimal = Decimal("0")


class DashboardCoveredSummary(BaseModel):
    total_articles: int
    commercial_lines: int
    stock_quantity: Decimal
    stock_value: Decimal
    consumption_quantity: Decimal
    consumption_value: Decimal


class DashboardForecasting(BaseModel):
    forecastable_articles: int
    cached_articles: int
    insufficient_history_articles: int
    no_history_articles: int
    forecast_cache_rows: int
    latest_forecast_at: datetime | None


class DashboardRiskLevelCounts(BaseModel):
    high: int
    medium: int
    low: int


class DashboardExpiryRiskCounts(DashboardRiskLevelCounts):
    unknown: int


class DashboardRisks(BaseModel):
    evaluated_articles: int
    unevaluated_articles: int
    shortage: DashboardRiskLevelCounts
    expiry: DashboardExpiryRiskCounts
    total_missing_qty: Decimal


class DashboardExpiryHorizons(BaseModel):
    expired_or_due: int
    less_30_days: int
    between_30_90_days: int
    more_90_days: int
    missing_expiry: int


class DashboardMonthlyConsumptionPoint(BaseModel):
    month: str
    quantity: Decimal
    value: Decimal = Decimal("0")


class DashboardDistributionPoint(BaseModel):
    key: str
    label: str
    article_count: int
    commercial_lines: int
    stock_quantity: Decimal
    stock_value: Decimal
    consumption_quantity: Decimal
    consumption_value: Decimal


class DashboardTopStockValuePoint(BaseModel):
    article_id: int
    nomenclature: str
    stock_quantity: Decimal
    stock_value: Decimal


class DashboardTopConsumptionValuePoint(BaseModel):
    article_id: int
    nomenclature: str
    consumption_quantity: Decimal
    consumption_value: Decimal


class DashboardStockByDepotPoint(BaseModel):
    depot: str
    stock_quantity: Decimal
    stock_value: Decimal


class DashboardCharts(BaseModel):
    monthly_consumption: list[DashboardMonthlyConsumptionPoint]
    families_distribution: list[DashboardDistributionPoint] = []
    depots_distribution: list[DashboardDistributionPoint] = []
    top_stock_value: list[DashboardTopStockValuePoint]
    top_consumption_value: list[DashboardTopConsumptionValuePoint] = []
    stock_by_depot: list[DashboardStockByDepotPoint]


class DashboardShortagePriorityItem(BaseModel):
    article_id: int
    nomenclature: str
    stock_total: Decimal
    prevision_qte: Decimal | None
    manque_qte: Decimal | None
    shortage_level: RiskLevel
    nearest_expiry_date: date | None


class DashboardExpiryPriorityItem(BaseModel):
    article_id: int
    nomenclature: str
    commercial_article: str
    lot: str | None
    expiry_date: date | None
    stock_quantity: Decimal
    expiry_percent: Decimal
    estimated_value_exposed: Decimal | None


class DashboardPriorityItems(BaseModel):
    shortage: list[DashboardShortagePriorityItem]
    expiry: list[DashboardExpiryPriorityItem]


class DashboardExpiryHorizonDetailItem(BaseModel):
    article_id: int | None
    nomenclature: str
    commercial_article: str
    stock_quantity: Decimal
    expiry_date: date | None
    category: str
    estimated_value_exposed: Decimal | None


class DashboardDetailLists(BaseModel):
    shortage_high: list[DashboardShortagePriorityItem]
    expiry_high: list[DashboardExpiryPriorityItem]
    expired_or_due: list[DashboardExpiryHorizonDetailItem]
    less_30_days: list[DashboardExpiryHorizonDetailItem]


class DashboardDetailRow(BaseModel):
    article_id: int | None
    nomenclature: str
    commercial_article: str | None = None
    famille_code: int | None = None
    depot: str | None = None
    stock_quantity: Decimal | None = None
    prevision_qte: Decimal | None = None
    manque_qte: Decimal | None = None
    expiry_date: date | None = None
    level: str | None = None
    category: str | None = None
    estimated_value_exposed: Decimal | None = None


class DashboardDetailResponse(BaseModel):
    kind: DashboardDetailKind
    total: int
    items: list[DashboardDetailRow]


class DashboardOverviewResponse(BaseModel):
    reference_date: date | None
    generated_at: datetime
    status: DashboardStatus
    inventory: DashboardInventory
    covered: DashboardCoveredSummary
    consumption: DashboardConsumption
    forecasting: DashboardForecasting
    risks: DashboardRisks
    expiry_horizons: DashboardExpiryHorizons
    charts: DashboardCharts
    priority_items: DashboardPriorityItems
    detail_lists: DashboardDetailLists


class DashboardCoverageGenerationResponse(BaseModel):
    generated: bool
    completed: bool
    cached_articles: int
    forecastable_articles: int
    coverage_percent: int
    generated_article_id: int | None = None
    generated_article_name: str | None = None
    message: str
