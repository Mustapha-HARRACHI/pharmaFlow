from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class RawDataSummary(BaseModel):
    total_rows: int
    total_import_batches: int
    min_fecha: datetime | None = None
    max_fecha: datetime | None = None
    missing_values_by_column: dict[str, int]


class DailyConsumptionsSummary(BaseModel):
    total_rows: int
    total_items: int
    total_services: int
    total_quantity: Decimal
    min_consumption_date: date | None = None
    max_consumption_date: date | None = None
