from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime
from io import BytesIO
from typing import Any, Literal

import pandas as pd
from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models import ArticleItem, RawData
from app.repositories import import_repository
from app.schemas.imports import (
    ArticleImportSummary,
    MissingValuesSummary,
    RejectedRowsSummary,
)
from app.services.article_preprocessing_service import (
    as_string_or_none,
    build_cleaned_article_name,
    parse_excel_date,
    parse_integer,
    parse_positive_integer,
)

VALID_ARTICLE_EXTENSIONS = (".xlsx",)
ARTICLE_EXPECTED_COLUMNS: tuple[tuple[str, str], ...] = (
    ("Depot", "depot"),
    ("code DCI", "code_dci"),
    ("dci", "dci"),
    ("idarticulo", "idarticulo"),
    ("familia", "familia"),
    ("grupo", "grupo"),
    ("subgrupo", "subgrupo"),
    ("Article", "article"),
    ("Lot", "lot"),
    ("Date permp", "date_permp"),
    ("Date 1er entree", "date_1er_entree"),
    ("Point Cmd", "point_cmd"),
    ("stockminimo", "stockminimo"),
    ("stockmaximo", "stockmaximo"),
    ("Stock", "stock"),
)
MAX_RAW_HEAD_ROWS = 5
MAX_REJECTED_SAMPLE_ROWS = 5


def _normalize_column_name(value: str) -> str:
    normalized = re.sub(r"[^\w]+", "", value or "")
    return normalized.strip().lower()


def _is_empty_value(value: Any) -> bool:
    if value is None:
        return True
    if pd.isna(value):
        return True
    return isinstance(value, str) and value.strip() == ""


def _to_string_raw_value(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, datetime):
        if value.hour == 0 and value.minute == 0 and value.second == 0 and value.microsecond == 0:
            return value.date().isoformat()
        return value.isoformat()
    if isinstance(value, pd.Timestamp):
        if value.hour == 0 and value.minute == 0 and value.second == 0 and value.microsecond == 0:
            return value.date().isoformat()
        return value.isoformat()
    text = str(value).strip()
    if re.search(r"(?:[T ]00:00:00(?:\.0+)?)$", text):
        return re.sub(r"(?:[T ]00:00:00(?:\.0+)?)$", "", text)
    return text


def _build_expected_map() -> dict[str, tuple[str, str]]:
    return {_normalize_column_name(display): (display, db_name) for display, db_name in ARTICLE_EXPECTED_COLUMNS}


def _map_columns(detected_columns: list[str]) -> tuple[dict[str, str], list[str], list[str]]:
    expected_map = _build_expected_map()
    db_to_actual_column: dict[str, str] = {}

    for column in detected_columns:
        normalized = _normalize_column_name(column)
        if normalized in expected_map:
            display_name, db_name = expected_map[normalized]
            if db_name not in db_to_actual_column:
                db_to_actual_column[db_name] = column

    missing_display_columns = [
        display_name
        for display_name, db_name in ARTICLE_EXPECTED_COLUMNS
        if db_name not in db_to_actual_column
    ]
    rejected_columns = [
        column
        for column in detected_columns
        if _normalize_column_name(column) not in expected_map
    ]
    return db_to_actual_column, missing_display_columns, rejected_columns


def _read_article_dataframe(file_name: str, file_bytes: bytes) -> pd.DataFrame:
    lower_name = file_name.lower()
    if not lower_name.endswith(VALID_ARTICLE_EXTENSIONS):
        raise AppException("Only .xlsx Article Database files are accepted.", status_code=400)
    try:
        return pd.read_excel(BytesIO(file_bytes), engine="openpyxl")
    except Exception as exc:
        raise AppException(f"Unable to read Excel file: {exc}", status_code=400) from exc


def _count_missing_values_per_column(df: pd.DataFrame, columns: list[str]) -> list[MissingValuesSummary]:
    summary: list[MissingValuesSummary] = []
    for column in columns:
        series = df[column]
        missing_count = int(series.apply(_is_empty_value).sum())
        summary.append(MissingValuesSummary(column=column, missing_count=missing_count))
    return summary


def _normalize_idarticulo(value: Any) -> str | None:
    text = as_string_or_none(value)
    if text is None:
        return None
    return text.casefold()


def _prepare_head_preview(rows_as_dict: list[dict[str, Any]]) -> list[dict[str, Any]]:
    head_rows = rows_as_dict[:MAX_RAW_HEAD_ROWS]
    return [
        {str(key): _to_string_raw_value(value) for key, value in row.items()}
        for row in head_rows
    ]


def _upsert_article_item_from_row(
    db: Session,
    *,
    item: ArticleItem | None,
    his_article_id: str,
    article_name: str,
    family_code: int | None,
    lot: str | None,
    date_permp: Any,
    date_1er_entree: Any,
    stock: Any,
) -> tuple[ArticleItem, bool]:
    cleaned_name = build_cleaned_article_name(article_name) or article_name
    parsed_date_permp = parse_excel_date(date_permp)
    parsed_date_1er_entree = parse_excel_date(date_1er_entree)
    parsed_stock = parse_positive_integer(stock)

    if item is None:
        created = import_repository.create_article_item(
            db,
            his_article_id=his_article_id,
            name=cleaned_name,
            family_code=family_code,
            lot=lot,
            date_permp=parsed_date_permp,
            date_1er_entree=parsed_date_1er_entree,
            stock=parsed_stock,
        )
        return created, True

    if cleaned_name:
        item.name = cleaned_name
    if family_code is not None:
        item.family_code = family_code
    if lot:
        item.lot = lot
    if parsed_date_permp is not None:
        item.date_permp = parsed_date_permp
    if parsed_date_1er_entree is not None:
        item.date_1er_entree = parsed_date_1er_entree
    if parsed_stock is not None:
        item.stock = parsed_stock
    return item, False


def import_article_database(
    db: Session,
    *,
    upload_file: UploadFile,
    imported_by_user_id: int | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> ArticleImportSummary:
    file_name = upload_file.filename or "article_database.xlsx"
    file_bytes = upload_file.file.read()
    if not file_bytes:
        raise AppException("Uploaded file is empty.", status_code=400)

    df = _read_article_dataframe(file_name, file_bytes)
    if len(df.columns) == 0:
        raise AppException("Uploaded file has no columns.", status_code=400)
    if df.empty:
        raise AppException("Uploaded file contains no data rows.", status_code=400)

    detected_columns = [str(column) for column in df.columns]
    db_to_actual_column, missing_columns, rejected_columns = _map_columns(detected_columns)
    if missing_columns:
        missing_text = ", ".join(missing_columns)
        raise AppException(
            f"Missing required columns: {missing_text}.",
            status_code=400,
        )

    rows_as_dict = df.to_dict(orient="records")
    missing_values_by_column = _count_missing_values_per_column(df, detected_columns)
    missing_values_total = int(sum(item.missing_count for item in missing_values_by_column))
    total_empty_values = missing_values_total

    id_column = db_to_actual_column["idarticulo"]
    article_column = db_to_actual_column["article"]

    normalized_id_values = [
        _normalize_idarticulo(row.get(id_column))
        for row in rows_as_dict
    ]
    duplicated_idarticulo_count = int(
        pd.Series([value for value in normalized_id_values if value is not None]).duplicated().sum()
    )

    conflicting_article_names_by_id: dict[str, set[str]] = defaultdict(set)
    rejected_missing_idarticulo_count = 0
    rejected_missing_article_count = 0
    rejected_missing_idarticulo_and_article_count = 0
    sample_missing_idarticulo_rows: list[dict[str, Any]] = []
    sample_missing_article_rows: list[dict[str, Any]] = []
    for row_index, row in enumerate(rows_as_dict, start=1):
        id_value = as_string_or_none(row.get(id_column))
        article_value = as_string_or_none(row.get(article_column))

        if id_value is None:
            rejected_missing_idarticulo_count += 1
            if len(sample_missing_idarticulo_rows) < MAX_REJECTED_SAMPLE_ROWS:
                sample_missing_idarticulo_rows.append(
                    {
                        "row_index": row_index,
                        "idarticulo": _to_string_raw_value(row.get(id_column)),
                        "article": _to_string_raw_value(row.get(article_column)),
                    }
                )
        if article_value is None:
            rejected_missing_article_count += 1
            if len(sample_missing_article_rows) < MAX_REJECTED_SAMPLE_ROWS:
                sample_missing_article_rows.append(
                    {
                        "row_index": row_index,
                        "idarticulo": _to_string_raw_value(row.get(id_column)),
                        "article": _to_string_raw_value(row.get(article_column)),
                    }
                )
        if id_value is None and article_value is None:
            rejected_missing_idarticulo_and_article_count += 1
        if id_value is None or article_value is None:
            continue
        conflicting_article_names_by_id[id_value.casefold()].add(article_value.casefold())

    conflicting_idarticulo_count = sum(
        1 for article_names in conflicting_article_names_by_id.values() if len(article_names) > 1
    )

    import_batch = import_repository.create_import_batch(
        db,
        file_name=file_name,
        rows_count=len(rows_as_dict),
        imported_by_user_id=imported_by_user_id,
    )

    raw_rows: list[RawData] = []
    for row in rows_as_dict:
        raw_rows.append(
            RawData(
                import_batch_id=import_batch.id,
                depot=_to_string_raw_value(row.get(db_to_actual_column["depot"])),
                code_dci=_to_string_raw_value(row.get(db_to_actual_column["code_dci"])),
                dci=_to_string_raw_value(row.get(db_to_actual_column["dci"])),
                idarticulo=_to_string_raw_value(row.get(db_to_actual_column["idarticulo"])),
                familia=_to_string_raw_value(row.get(db_to_actual_column["familia"])),
                grupo=_to_string_raw_value(row.get(db_to_actual_column["grupo"])),
                subgrupo=_to_string_raw_value(row.get(db_to_actual_column["subgrupo"])),
                article=_to_string_raw_value(row.get(db_to_actual_column["article"])),
                lot=_to_string_raw_value(row.get(db_to_actual_column["lot"])),
                date_permp=_to_string_raw_value(row.get(db_to_actual_column["date_permp"])),
                date_1er_entree=_to_string_raw_value(row.get(db_to_actual_column["date_1er_entree"])),
                point_cmd=_to_string_raw_value(row.get(db_to_actual_column["point_cmd"])),
                stockminimo=_to_string_raw_value(row.get(db_to_actual_column["stockminimo"])),
                stockmaximo=_to_string_raw_value(row.get(db_to_actual_column["stockmaximo"])),
                stock=_to_string_raw_value(row.get(db_to_actual_column["stock"])),
            )
        )

    raw_rows_inserted = import_repository.add_raw_rows(db, raw_rows)

    seen_business_ids: set[str] = set()
    article_items_inserted = 0
    article_items_updated = 0
    skipped_article_rows = 0

    for row in rows_as_dict:
        his_article_id = as_string_or_none(row.get(db_to_actual_column["idarticulo"]))
        article_name = as_string_or_none(row.get(db_to_actual_column["article"]))
        if his_article_id is None or article_name is None:
            skipped_article_rows += 1
            continue

        normalized_business_id = his_article_id.casefold()
        if normalized_business_id in seen_business_ids:
            skipped_article_rows += 1
            continue
        seen_business_ids.add(normalized_business_id)

        existing_item = import_repository.get_article_item_by_his_id(db, his_article_id)
        _, created = _upsert_article_item_from_row(
            db,
            item=existing_item,
            his_article_id=his_article_id,
            article_name=article_name,
            family_code=parse_integer(row.get(db_to_actual_column["familia"])),
            lot=as_string_or_none(row.get(db_to_actual_column["lot"])),
            date_permp=row.get(db_to_actual_column["date_permp"]),
            date_1er_entree=row.get(db_to_actual_column["date_1er_entree"]),
            stock=row.get(db_to_actual_column["stock"]),
        )
        if created:
            article_items_inserted += 1
        else:
            article_items_updated += 1

    status: Literal["success", "partial_success", "failed"] = "success"
    if skipped_article_rows > 0:
        status = "partial_success"
    if article_items_inserted == 0 and article_items_updated == 0:
        status = "failed"

    head_preview = _prepare_head_preview(rows_as_dict)
    summary_payload: dict[str, Any] = {
        "import_batch_id": import_batch.id,
        "status": status,
        "file_name": file_name,
        "file_size": len(file_bytes),
        "rows_count": len(rows_as_dict),
        "columns_count": len(detected_columns),
        "detected_columns": detected_columns,
        "missing_values_total": missing_values_total,
        "missing_values_by_column": [item.model_dump() for item in missing_values_by_column],
        "duplicated_idarticulo_count": duplicated_idarticulo_count,
        "conflicting_idarticulo_count": conflicting_idarticulo_count,
        "total_empty_values": total_empty_values,
        "rejected_columns": rejected_columns,
        "rejected_rows": {
            "missing_idarticulo_and_article_count": rejected_missing_idarticulo_and_article_count,
            "missing_idarticulo_count": rejected_missing_idarticulo_count,
            "missing_article_count": rejected_missing_article_count,
            "sample_missing_idarticulo_rows": sample_missing_idarticulo_rows,
            "sample_missing_article_rows": sample_missing_article_rows,
            # Legacy aliases kept in payload for backward compatibility.
            "empty_idarticulo": rejected_missing_idarticulo_count,
            "empty_article": rejected_missing_article_count,
        },
        "head_preview": head_preview,
        # Legacy alias kept in payload for backward compatibility.
        "raw_head": head_preview,
        "raw_rows_inserted": raw_rows_inserted,
        "article_items_inserted": article_items_inserted,
        "article_items_updated": article_items_updated,
        "skipped_article_rows": skipped_article_rows,
    }

    import_repository.create_audit_log(
        db,
        user_id=imported_by_user_id,
        action="IMPORT_ARTICLE_DATABASE",
        entity_type="import_batches",
        entity_id=str(import_batch.id),
        description=f"Imported Article Database file '{file_name}' with {raw_rows_inserted} raw rows.",
        metadata=summary_payload,
        ip_address=ip_address,
        user_agent=user_agent,
    )

    db.commit()
    return ArticleImportSummary(
        import_batch_id=import_batch.id,
        status=status,
        file_name=file_name,
        file_size=len(file_bytes),
        rows_count=len(rows_as_dict),
        columns_count=len(detected_columns),
        detected_columns=detected_columns,
        missing_values_total=missing_values_total,
        missing_values_by_column=missing_values_by_column,
        duplicated_idarticulo_count=duplicated_idarticulo_count,
        conflicting_idarticulo_count=conflicting_idarticulo_count,
        total_empty_values=total_empty_values,
        rejected_columns=rejected_columns,
        rejected_rows=RejectedRowsSummary(
            missing_idarticulo_and_article_count=rejected_missing_idarticulo_and_article_count,
            missing_idarticulo_count=rejected_missing_idarticulo_count,
            missing_article_count=rejected_missing_article_count,
            sample_missing_idarticulo_rows=sample_missing_idarticulo_rows,
            sample_missing_article_rows=sample_missing_article_rows,
            empty_idarticulo=rejected_missing_idarticulo_count,
            empty_article=rejected_missing_article_count,
        ),
        head_preview=head_preview,
        raw_head=head_preview,
        raw_rows_inserted=raw_rows_inserted,
        article_items_inserted=article_items_inserted,
        article_items_updated=article_items_updated,
        skipped_article_rows=skipped_article_rows,
    )
