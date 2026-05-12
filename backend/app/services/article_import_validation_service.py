from __future__ import annotations

import re
from io import BytesIO
from typing import Any

import pandas as pd
from fastapi import UploadFile

from app.schemas.article_import_validation import (
    ArticleImportValidationReport,
    ArticleValidationSampleRow,
)

SUPPORTED_FILE_EXTENSIONS = (".csv", ".xlsx", ".xls", ".xlsm", ".xltx", ".xltm")
REQUIRED_COLUMNS = ("Article", "idarticulo")
MAX_SAMPLE_ROWS = 5


def _get_file_type(file_name: str) -> str:
    if "." not in file_name:
        return ""
    return file_name.rsplit(".", 1)[1].strip().lower()


def _build_report(file_name: str) -> ArticleImportValidationReport:
    return ArticleImportValidationReport(
        is_valid=True,
        file_name=file_name,
        file_type=_get_file_type(file_name),
    )


def _set_hard_error(report: ArticleImportValidationReport, message: str) -> ArticleImportValidationReport:
    report.is_valid = False
    report.errors.append(message)
    return report


def _normalize_column_name(value: Any) -> str:
    return str(value or "").strip().lower()


def _is_article_header(normalized_column: str) -> bool:
    return normalized_column == "article"


def _is_idarticulo_header(normalized_column: str) -> bool:
    collapsed = re.sub(r"[ _]+", "", normalized_column)
    return collapsed == "idarticulo"


def _map_required_columns(columns: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for column in columns:
        normalized = _normalize_column_name(column)
        if "Article" not in mapping and _is_article_header(normalized):
            mapping["Article"] = column
            continue
        if "idarticulo" not in mapping and _is_idarticulo_header(normalized):
            mapping["idarticulo"] = column
    return mapping


def _as_text_or_none(value: Any) -> str | None:
    if value is None:
        return None
    if pd.isna(value):
        return None
    text = str(value).strip()
    return text if text else None


def _read_article_dataframe(file_name: str, file_bytes: bytes) -> pd.DataFrame:
    lower_name = file_name.lower()
    try:
        if lower_name.endswith(".csv"):
            return pd.read_csv(BytesIO(file_bytes))
        return pd.read_excel(BytesIO(file_bytes), engine="openpyxl")
    except Exception:
        raise ValueError("Invalid article database file. The file is unreadable or corrupted.") from None


def validate_article_database_file(*, upload_file: UploadFile) -> ArticleImportValidationReport:
    file_name = upload_file.filename or "uploaded_file"
    report = _build_report(file_name)
    lower_name = file_name.lower()

    if not lower_name.endswith(SUPPORTED_FILE_EXTENSIONS):
        return _set_hard_error(
            report,
            "Unsupported file type. Accepted formats are: .csv, .xlsx, .xls, .xlsm, .xltx, .xltm.",
        )

    file_bytes = upload_file.file.read()
    if not file_bytes:
        return _set_hard_error(report, "Invalid article database file. The uploaded file is empty.")

    try:
        df = _read_article_dataframe(file_name, file_bytes)
    except ValueError as exc:
        return _set_hard_error(report, str(exc))

    report.total_columns = int(len(df.columns))
    if report.total_columns == 0:
        return _set_hard_error(report, "Invalid article database file. The file has no columns.")

    report.total_rows = int(len(df))
    if report.total_rows == 0:
        return _set_hard_error(report, "Invalid article database file. The file has no data rows.")

    detected_columns = [str(column) for column in df.columns]
    column_mapping = _map_required_columns(detected_columns)
    report.missing_required_columns = [column for column in REQUIRED_COLUMNS if column not in column_mapping]

    if report.missing_required_columns:
        missing_columns = ", ".join(report.missing_required_columns)
        return _set_hard_error(
            report,
            f"Invalid article database structure. Missing required columns: {missing_columns}.",
        )

    article_column = column_mapping["Article"]
    idarticulo_column = column_mapping["idarticulo"]

    missing_article_count = 0
    missing_idarticulo_count = 0
    conflicts_by_id: dict[str, dict[str, set[str]]] = {}

    for row_index, source_row in enumerate(df.to_dict(orient="records"), start=2):
        article_value = _as_text_or_none(source_row.get(article_column))
        idarticulo_value = _as_text_or_none(source_row.get(idarticulo_column))

        if article_value is None:
            missing_article_count += 1
            if len(report.sample_invalid_rows) < MAX_SAMPLE_ROWS:
                report.sample_invalid_rows.append(
                    ArticleValidationSampleRow(
                        row_index=row_index,
                        issue="Article is empty.",
                        article=None,
                        idarticulo=idarticulo_value,
                    )
                )

        if idarticulo_value is None:
            missing_idarticulo_count += 1
            if len(report.sample_invalid_rows) < MAX_SAMPLE_ROWS:
                report.sample_invalid_rows.append(
                    ArticleValidationSampleRow(
                        row_index=row_index,
                        issue="idarticulo is empty.",
                        article=article_value,
                        idarticulo=None,
                    )
                )

        if article_value is None or idarticulo_value is None:
            continue

        normalized_id = idarticulo_value.strip().casefold()
        normalized_article = article_value.strip().casefold()
        entry = conflicts_by_id.setdefault(
            normalized_id,
            {"normalized_article_names": set(), "original_article_names": set(), "original_id_values": set()},
        )
        entry["normalized_article_names"].add(normalized_article)
        entry["original_article_names"].add(article_value)
        entry["original_id_values"].add(idarticulo_value)

    report.row_issues.missing_article_count = missing_article_count
    report.row_issues.missing_idarticulo_count = missing_idarticulo_count

    if missing_article_count == report.total_rows:
        return _set_hard_error(report, "Invalid article database file. The Article column is empty for all rows.")

    if missing_idarticulo_count == report.total_rows:
        return _set_hard_error(report, "Invalid article database file. The idarticulo column is empty for all rows.")

    conflicting_ids = {
        key: value for key, value in conflicts_by_id.items() if len(value["normalized_article_names"]) > 1
    }
    report.row_issues.conflicting_article_names_count = len(conflicting_ids)

    if missing_article_count > 0:
        report.warnings.append(
            f"Some rows have an empty Article value ({missing_article_count} row(s))."
        )

    if missing_idarticulo_count > 0:
        report.warnings.append(
            f"Some rows have an empty idarticulo value ({missing_idarticulo_count} row(s))."
        )

    if conflicting_ids:
        report.warnings.append(
            "Some idarticulo values are associated with different Article names."
            + f" ({len(conflicting_ids)} conflicting idarticulo value(s))."
        )
        for key, value in conflicting_ids.items():
            if len(report.sample_invalid_rows) >= MAX_SAMPLE_ROWS:
                break
            report.sample_invalid_rows.append(
                ArticleValidationSampleRow(
                    row_index=None,
                    issue="Conflicting Article names for the same idarticulo.",
                    article=None,
                    idarticulo=next(iter(value["original_id_values"]), key),
                    details={"article_names": sorted(value["original_article_names"])},
                )
            )

    return report
