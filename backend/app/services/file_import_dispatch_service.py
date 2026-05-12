from __future__ import annotations

import re
from io import BytesIO
from typing import Any, Literal

import pandas as pd
from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.schemas.imports import ArticleImportSummary, ImportSummary, RejectedRowsSummary
from app.services import article_import_service, import_service

FILE_KIND = Literal["article", "consumption"]

ARTICLE_REQUIRED_COLUMNS = (
    "Depot",
    "code DCI",
    "dci",
    "idarticulo",
    "familia",
    "grupo",
    "subgrupo",
    "Article",
    "Lot",
    "Date permp",
    "Date 1er entree",
    "Point Cmd",
    "stockminimo",
    "stockmaximo",
    "Stock",
)

CONSUMPTION_REQUIRED_COLUMNS = (
    "code dci",
    "dci",
    "numero",
    "fecha",
    "idarticulo",
    "familia",
    "grupo",
    "subgrupo",
    "article",
    "qte",
    "service",
)
CONSUMPTION_FALLBACK_SERVICE_COLUMNS = ("service", "service_id")

VALID_EXCEL_EXTENSIONS = (".xlsx",)
VALID_IMPORT_EXTENSIONS = VALID_EXCEL_EXTENSIONS


def _normalize_column_name(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = text.replace("é", "e")
    return re.sub(r"[^a-z0-9]+", "", text)


def _is_supported_file(file_name: str) -> bool:
    lower = file_name.lower()
    return lower.endswith(VALID_IMPORT_EXTENSIONS)


def _read_columns(file_name: str, file_bytes: bytes) -> list[str]:
    try:
        df = pd.read_excel(BytesIO(file_bytes), engine="openpyxl", nrows=0)
    except Exception as exc:
        raise AppException(f"Unable to read Excel file headers: {exc}", status_code=400) from exc
    return [str(column) for column in df.columns]


def _matches_all_required_columns(detected_columns: list[str], required_columns: tuple[str, ...]) -> bool:
    detected = {_normalize_column_name(column) for column in detected_columns}
    required = {_normalize_column_name(column) for column in required_columns}
    return required.issubset(detected)


def _matches_consumption_required_columns(detected_columns: list[str]) -> bool:
    detected = {_normalize_column_name(column) for column in detected_columns}
    fallback_service = {_normalize_column_name(column) for column in CONSUMPTION_FALLBACK_SERVICE_COLUMNS}
    base_required = {
        _normalize_column_name(column)
        for column in CONSUMPTION_REQUIRED_COLUMNS
        if _normalize_column_name(column) not in fallback_service
    }
    return base_required.issubset(detected) and bool(detected.intersection(fallback_service))


def _matched_required_columns_count(detected_columns: list[str], required_columns: tuple[str, ...]) -> int:
    detected = {_normalize_column_name(column) for column in detected_columns}
    required = {_normalize_column_name(column) for column in required_columns}
    return len(detected.intersection(required))


def _detect_file_kind(file_name: str, file_bytes: bytes) -> FILE_KIND:
    detected_columns = _read_columns(file_name, file_bytes)

    is_article = _matches_all_required_columns(detected_columns, ARTICLE_REQUIRED_COLUMNS)
    is_consumption = _matches_consumption_required_columns(detected_columns)

    if is_article and not is_consumption:
        return "article"
    if is_consumption and not is_article:
        return "consumption"
    if is_article and is_consumption:
        return "article"

    article_score = _matched_required_columns_count(detected_columns, ARTICLE_REQUIRED_COLUMNS)
    consumption_score = _matched_required_columns_count(detected_columns, CONSUMPTION_REQUIRED_COLUMNS)
    if article_score > 0 or consumption_score > 0:
        return "article" if article_score >= consumption_score else "consumption"

    required_columns_message = (
        "Invalid file structure. The file must contain a complete required columns set of either:\n"
        f"- {', '.join(ARTICLE_REQUIRED_COLUMNS)}\n"
        f"- {', '.join(CONSUMPTION_REQUIRED_COLUMNS)}"
    )
    raise AppException(required_columns_message, status_code=400)


def _to_article_summary(consumption_summary: ImportSummary) -> ArticleImportSummary:
    rejected_columns = import_service.build_consumption_rejected_columns(consumption_summary.detected_columns)
    return ArticleImportSummary(
        import_batch_id=consumption_summary.import_batch_id,
        status=consumption_summary.status,
        file_name=consumption_summary.file_name,
        file_size=consumption_summary.file_size,
        rows_count=consumption_summary.total_rows,
        columns_count=consumption_summary.total_columns,
        detected_columns=consumption_summary.detected_columns,
        missing_values_total=consumption_summary.missing_values_total,
        missing_values_by_column=consumption_summary.missing_values_by_column,
        duplicated_idarticulo_count=consumption_summary.duplicated_rows_count,
        conflicting_idarticulo_count=0,
        total_empty_values=consumption_summary.missing_values_total,
        rejected_columns=rejected_columns,
        rejected_rows=RejectedRowsSummary(
            missing_idarticulo_and_article_count=0,
            missing_idarticulo_count=0,
            missing_article_count=0,
            sample_missing_idarticulo_rows=[],
            sample_missing_article_rows=[],
            empty_idarticulo=0,
            empty_article=0,
        ),
        head_preview=[],
        raw_head=[],
        raw_rows_inserted=consumption_summary.raw_rows_inserted,
        article_items_inserted=0,
        article_items_updated=0,
        skipped_article_rows=consumption_summary.skipped_rows,
    )


def import_supported_file(
    db: Session,
    *,
    upload_file: UploadFile,
    imported_by_user_id: int | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> ArticleImportSummary:
    file_name = upload_file.filename or "uploaded_file"
    if not _is_supported_file(file_name):
        raise AppException(
            "Unsupported file type. Accepted format is: .xlsx.",
            status_code=400,
        )

    file_bytes = upload_file.file.read()
    if not file_bytes:
        raise AppException("Uploaded file is empty.", status_code=400)

    file_kind = _detect_file_kind(file_name, file_bytes)
    upload_file.file.seek(0)

    if file_kind == "article":
        return article_import_service.import_article_database(
            db,
            upload_file=upload_file,
            imported_by_user_id=imported_by_user_id,
            ip_address=ip_address,
            user_agent=user_agent,
        )

    summary = import_service.import_consumptions_excel(
        db,
        upload_file=upload_file,
        imported_by_user_id=imported_by_user_id,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    return _to_article_summary(summary)
