from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class MissingValuesSummary(BaseModel):
    column: str
    missing_count: int


class ImportErrorSample(BaseModel):
    row_index: int
    reason: str
    raw_values: dict[str, Any] | None = None


class FileAnalysisSummary(BaseModel):
    total_rows: int
    total_columns: int
    detected_columns: list[str]
    missing_values_total: int
    missing_values_by_column: list[MissingValuesSummary]
    duplicated_rows_count: int
    invalid_fecha_count: int
    invalid_qte_count: int
    normalized_rows_count: int
    skipped_rows_count: int
    errors_sample: list[ImportErrorSample] = Field(default_factory=list)


class ImportSummary(FileAnalysisSummary):
    import_batch_id: int
    status: Literal["success", "partial_success", "failed"]
    file_name: str
    raw_rows_inserted: int
    normalized_rows_inserted: int
    skipped_rows: int


class ImportBatchRead(BaseModel):
    id: int
    file_name: str
    imported_at: datetime
    rows_count: int
    imported_by_user_id: int | None = None

    model_config = ConfigDict(from_attributes=True)


class RawDataRead(BaseModel):
    id: int
    import_batch_id: int
    code_dci: str | None = None
    dci: str | None = None
    numero: str | None = None
    fecha: datetime | None = None
    idarticulo: str | None = None
    familia: str | None = None
    grupo: str | None = None
    subgrupo: str | None = None
    article: str | None = None
    qte: str | None = None
    service: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RawDataPage(BaseModel):
    import_batch_id: int
    total: int
    page: int
    page_size: int
    items: list[RawDataRead]
