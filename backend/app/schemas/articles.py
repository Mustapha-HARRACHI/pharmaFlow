from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ArticleBase(BaseModel):
    his_article_id: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1)
    family_code: int | None = None
    lot: str | None = None
    date_permp: date | None = None
    date_1er_entree: date | None = None
    stock: Decimal | None = None
    pareto_classification: str | None = None
    atc: str | None = None
    cold_chain: bool | None = None

    @field_validator("date_permp", "date_1er_entree", mode="before")
    @classmethod
    def parse_supported_date_formats(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return None
            normalized = text.replace(" ", "")
            for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
                try:
                    return datetime.strptime(normalized, fmt).date()
                except ValueError:
                    continue
        return value

    @field_validator("family_code")
    @classmethod
    def validate_family_code(cls, value: int | None) -> int | None:
        if value is None:
            return None
        if value not in {900, 901}:
            raise ValueError("Family Code must be 900 or 901.")
        return value

    @field_validator("date_1er_entree")
    @classmethod
    def validate_first_entry_date(cls, value: date | None) -> date | None:
        if value is None:
            return None
        if value > date.today():
            raise ValueError("Date 1er entree cannot be after today.")
        return value

    @field_validator("stock")
    @classmethod
    def validate_stock(cls, value: Decimal | None) -> Decimal | None:
        if value is None:
            return None
        if value <= 0:
            raise ValueError("Stock must be a positive integer.")
        if value != value.to_integral_value():
            raise ValueError("Stock must be a positive integer.")
        return value

    @field_validator("pareto_classification", mode="before")
    @classmethod
    def validate_pareto(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("Pareto classification is required.")
        normalized = value.strip().upper()
        if normalized not in {"A", "B", "C"}:
            raise ValueError("Pareto classification must be one of: A, B, C.")
        return normalized


class ArticleCreate(ArticleBase):
    pass


class ArticleUpdate(ArticleBase):
    is_active: bool | None = None


class ArticleRead(BaseModel):
    id: int
    his_article_id: str
    name: str
    family_code: int | None = None
    lot: str | None = None
    date_permp: date | None = None
    date_1er_entree: date | None = None
    stock: Decimal | None = None
    pareto_classification: str | None = None
    atc: str | None = None
    cold_chain: bool | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ArticleListPage(BaseModel):
    items: list[ArticleRead]
    total: int
    page: int
    page_size: int


class FamilyCodeOption(BaseModel):
    value: int
    count: int


class ArticleConsumptionChartPoint(BaseModel):
    bucket_date: date
    quantity: Decimal


class ArticleConsumptionTableRow(BaseModel):
    idarticulo: str
    consumption_date: date
    article_name: str | None = None
    total_quantity: Decimal


class ArticleConsumptionDashboard(BaseModel):
    article_id: int
    his_article_id: str
    article_name: str
    period: str
    start_date: date
    end_date: date
    consumption_count: int
    total_quantity: Decimal
    unique_services_count: int
    active_days_count: int
    chart: list[ArticleConsumptionChartPoint]
    rows: list[ArticleConsumptionTableRow]
    available_start_date: date | None = None
    available_end_date: date | None = None
