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
    file_size: int = 0
    raw_rows_inserted: int
    normalized_rows_inserted: int
    skipped_rows: int


class RejectedRowsSummary(BaseModel):
    missing_idarticulo_and_article_count: int = 0
    missing_idarticulo_count: int
    missing_article_count: int
    sample_missing_idarticulo_rows: list[dict[str, Any]] = Field(default_factory=list)
    sample_missing_article_rows: list[dict[str, Any]] = Field(default_factory=list)
    # Legacy aliases kept for compatibility with older clients.
    empty_idarticulo: int | None = None
    empty_article: int | None = None


class ArticleImportSummary(BaseModel):
    import_batch_id: int
    status: Literal["success", "partial_success", "failed"]
    file_name: str
    file_size: int
    rows_count: int
    columns_count: int
    detected_columns: list[str]
    missing_values_total: int
    missing_values_by_column: list[MissingValuesSummary]
    duplicated_idarticulo_count: int
    conflicting_idarticulo_count: int
    total_empty_values: int
    rejected_columns: list[str]
    rejected_rows: RejectedRowsSummary
    head_preview: list[dict[str, Any]]
    # Legacy alias kept for compatibility with older clients.
    raw_head: list[dict[str, Any]] | None = None
    raw_rows_inserted: int
    article_items_inserted: int
    article_items_updated: int
    skipped_article_rows: int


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
    depot: str | None = None
    idarticulo: str | None = None
    familia: str | None = None
    grupo: str | None = None
    subgrupo: str | None = None
    article: str | None = None
    lot: str | None = None
    date_permp: str | None = None
    date_1er_entree: str | None = None
    point_cmd: str | None = None
    stockminimo: str | None = None
    stockmaximo: str | None = None
    stock: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RawDataPage(BaseModel):
    import_batch_id: int
    total: int
    page: int
    page_size: int
    items: list[RawDataRead]
