from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ArticleValidationRowIssues(BaseModel):
    missing_article_count: int = 0
    missing_idarticulo_count: int = 0
    conflicting_article_names_count: int = 0


class ArticleValidationSampleRow(BaseModel):
    row_index: int | None = None
    issue: str
    article: str | None = None
    idarticulo: str | None = None
    details: dict[str, Any] | None = None


class ArticleImportValidationReport(BaseModel):
    is_valid: bool
    file_name: str
    file_type: str
    total_rows: int = 0
    total_columns: int = 0
    required_columns: list[str] = Field(default_factory=lambda: ["Article", "idarticulo"])
    missing_required_columns: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    row_issues: ArticleValidationRowIssues = Field(default_factory=ArticleValidationRowIssues)
    sample_invalid_rows: list[ArticleValidationSampleRow] = Field(default_factory=list)
