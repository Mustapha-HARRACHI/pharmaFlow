from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ImportClass(StrEnum):
    """Supported Excel import classes."""

    articles = "articles"
    consommations = "consommations"


class ImportStatus(StrEnum):
    """Import pipeline status."""

    pending = "pending"
    validating = "validating"
    cleaned = "cleaned"
    processed = "processed"
    inserted = "inserted"
    success = "success"
    failed = "failed"


class ImportColumnInspection(BaseModel):
    """Column-level validation and quality summary."""

    name: str
    required: bool = False
    present: bool = True
    null_count: int = 0
    empty_count: int = 0
    invalid_count: int = 0


class ImportErrorItem(BaseModel):
    """One import validation or processing error."""

    row_number: int | None = None
    column: str | None = None
    message: str


class ImportAnalysisSummary(BaseModel):
    """Summary returned to the frontend after validation or import execution."""

    file_name: str
    file_size_bytes: int = 0
    import_class: ImportClass
    status: ImportStatus

    rows_total: int = 0
    columns_total: int = 0
    rows_accepted: int = 0
    rows_rejected: int = 0
    rows_inserted_or_updated: int = 0
    rows_skipped: int = 0
    rows_ignored: int = 0
    referenced_articles_count: int = 0
    recognized_articles_count: int = 0
    unrecognized_articles_count: int = 0

    duplicates_count: int = 0
    empty_cells_count: int = 0

    required_columns: list[str] = Field(default_factory=list)
    missing_columns: list[str] = Field(default_factory=list)
    columns: list[ImportColumnInspection] = Field(default_factory=list)
    errors: list[ImportErrorItem] = Field(default_factory=list)

    message: str | None = None


class ImportValidationResponse(BaseModel):
    """Response returned after file validation only."""

    is_valid: bool
    summary: ImportAnalysisSummary


class ImportExecutionResponse(BaseModel):
    """Response returned after full import execution."""

    success: bool
    summary: ImportAnalysisSummary
    audit_action: str | None = None


class ImportActivityItem(BaseModel):
    """Import activity item displayed from audit logs."""

    id_audit: int
    action: str
    date_action: datetime
    id_user: int | None = None

    model_config = ConfigDict(from_attributes=True)
