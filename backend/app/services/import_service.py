from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from io import BytesIO
from typing import Any

import pandas as pd
from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models import ArticleItem, ConsumptionData, ImportBatch, RawData, Service
from app.repositories import import_repository
from app.schemas.imports import FileAnalysisSummary, ImportErrorSample, ImportSummary
from app.services.file_analysis_service import (
    CANONICAL_COLUMNS,
    as_string_or_none,
    build_missing_values_summary,
    canonical_column_mapping,
    normalize_column_name,
    parse_fecha,
    parse_quantity,
    row_error_sample,
)

VALID_EXCEL_EXTENSIONS = (".xlsx",)
VALID_IMPORT_EXTENSIONS = VALID_EXCEL_EXTENSIONS
CONSUMPTION_ALLOWED_COLUMNS = (
    "code_dci",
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
    "service_id",
    "service id",
)


def _validate_import_file(file_name: str) -> None:
    lower_name = file_name.lower()
    if not lower_name.endswith(VALID_IMPORT_EXTENSIONS):
        raise AppException(
            "Only Excel files (.xlsx) are supported.",
            status_code=400,
        )


def _read_dataframe_from_upload(file_name: str, file_bytes: bytes) -> pd.DataFrame:
    try:
        return pd.read_excel(BytesIO(file_bytes), engine="openpyxl")
    except Exception as exc:
        raise AppException(f"Unable to read Excel file: {exc}", status_code=400) from exc


def _build_canonical_row(source_row: dict[str, Any], mapping: dict[str, str]) -> dict[str, Any]:
    return {column: source_row.get(mapping[column]) if column in mapping else None for column in CANONICAL_COLUMNS}


def _determine_status(consumptions_rows_inserted: int, skipped_rows: int) -> str:
    if consumptions_rows_inserted == 0:
        return "failed"
    if skipped_rows > 0:
        return "partial_success"
    return "success"


def _analyze_dataframe(df: pd.DataFrame, detected_columns: list[str]) -> tuple[dict[str, Any], dict[str, str]]:
    mapping = canonical_column_mapping(detected_columns)
    missing_total, missing_by_column = build_missing_values_summary(df)
    return (
        {
            "total_rows": int(len(df)),
            "total_columns": int(len(detected_columns)),
            "detected_columns": detected_columns,
            "missing_values_total": int(missing_total),
            "missing_values_by_column": [item.model_dump() for item in missing_by_column],
            "duplicated_rows_count": int(df.duplicated().sum()),
        },
        mapping,
    )


def build_consumption_rejected_columns(detected_columns: list[str]) -> list[str]:
    allowed = {normalize_column_name(column) for column in CONSUMPTION_ALLOWED_COLUMNS}
    return [column for column in detected_columns if normalize_column_name(column) not in allowed]


def _get_or_create_article_item(
    db: Session,
    article_cache: dict[str, ArticleItem],
    *,
    his_article_id: str,
    article_name: str,
    family_code: int | None,
) -> ArticleItem:
    cached = article_cache.get(his_article_id)
    if cached is not None:
        return cached

    existing = import_repository.get_article_item_by_his_id(db, his_article_id)
    if existing is not None:
        if not existing.name and article_name:
            existing.name = article_name
        article_cache[his_article_id] = existing
        return existing

    created = import_repository.create_article_item(
        db,
        his_article_id=his_article_id,
        name=article_name,
        family_code=family_code,
    )
    article_cache[his_article_id] = created
    return created


def _get_or_create_service(
    db: Session,
    service_cache: dict[str, Service],
    *,
    service_name: str,
) -> Service:
    cached = service_cache.get(service_name)
    if cached is not None:
        return cached

    existing = import_repository.get_service_by_name(db, service_name)
    if existing is not None:
        service_cache[service_name] = existing
        return existing

    created = import_repository.create_service(db, service_name)
    service_cache[service_name] = created
    return created


def _parse_int_or_none(value: Any) -> int | None:
    text = as_string_or_none(value)
    if text is None:
        return None
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def _parse_int_from_decimal_or_none(value: Any) -> int | None:
    text = as_string_or_none(value)
    if text is None:
        return None
    normalized = text.replace(" ", "").replace(",", ".")
    try:
        decimal_value = Decimal(normalized)
    except (InvalidOperation, ValueError):
        return None
    return int(decimal_value.to_integral_value(rounding=ROUND_HALF_UP))


def import_consumptions_excel(
    db: Session,
    *,
    upload_file: UploadFile,
    imported_by_user_id: int | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> ImportSummary:
    file_name = upload_file.filename or "uploaded_file.xlsx"
    _validate_import_file(file_name)

    file_bytes = upload_file.file.read()
    if not file_bytes:
        raise AppException("Uploaded file is empty.", status_code=400)

    df = _read_dataframe_from_upload(file_name, file_bytes)

    if df.empty:
        raise AppException("Uploaded file contains no data rows.", status_code=400)

    detected_columns = [str(column) for column in df.columns]
    base_analysis, mapping = _analyze_dataframe(df, detected_columns)
    rejected_columns = build_consumption_rejected_columns(detected_columns)
    rows_as_dict = df.to_dict(orient="records")

    import_batch = import_repository.create_import_batch(
        db,
        file_name=file_name,
        rows_count=len(rows_as_dict),
        imported_by_user_id=imported_by_user_id,
    )

    consumptions_rows_to_insert: list[ConsumptionData] = []
    invalid_fecha_count = 0
    invalid_qte_count = 0
    skipped_rows = 0
    normalized_rows_inserted = 0
    errors_sample: list[ImportErrorSample] = []

    article_cache: dict[str, ArticleItem] = {}
    service_cache: dict[str, Service] = {}
    normalized_cache: dict[tuple[int, Any, int, int | None], Any] = {}

    for idx, source_row in enumerate(rows_as_dict, start=1):
        canonical = _build_canonical_row(source_row, mapping)

        parsed_fecha, is_invalid_fecha = parse_fecha(canonical.get("fecha"))
        parsed_qte, is_invalid_qte = parse_quantity(canonical.get("qte"))

        if is_invalid_fecha:
            invalid_fecha_count += 1
        if is_invalid_qte:
            invalid_qte_count += 1

        reasons: list[str] = []
        if is_invalid_fecha:
            reasons.append("Invalid fecha")
        if parsed_fecha is None and not is_invalid_fecha:
            reasons.append("Missing fecha")
        if is_invalid_qte:
            reasons.append("Invalid qte")
        if parsed_qte is None and not is_invalid_qte:
            reasons.append("Missing qte")

        his_article_id = as_string_or_none(canonical.get("idarticulo"))
        article_name = as_string_or_none(canonical.get("article"))
        if not his_article_id:
            reasons.append("Missing idarticulo")
        if not article_name:
            reasons.append("Missing article")

        if reasons:
            skipped_rows += 1
            if len(errors_sample) < 10:
                errors_sample.append(row_error_sample(idx, "; ".join(reasons), canonical))
            continue

        item = _get_or_create_article_item(
            db,
            article_cache,
            his_article_id=his_article_id,
            article_name=article_name,
            family_code=_parse_int_or_none(canonical.get("familia")),
        )

        service_id: int | None = None
        service_name = as_string_or_none(canonical.get("service"))
        if service_name:
            service_obj = _get_or_create_service(db, service_cache, service_name=service_name)
            service_id = service_obj.id

        consumptions_rows_to_insert.append(
            ConsumptionData(
                import_batch_id=import_batch.id,
                code_dci=as_string_or_none(canonical.get("code_dci")),
                dci=as_string_or_none(canonical.get("dci")),
                numero=_parse_int_or_none(canonical.get("numero")),
                fecha=parsed_fecha.date(),
                idarticulo=his_article_id,
                familia=_parse_int_or_none(canonical.get("familia")),
                grupo=as_string_or_none(canonical.get("grupo")),
                subgrupo=_parse_int_or_none(canonical.get("subgrupo")),
                article=article_name,
                qte=_parse_int_from_decimal_or_none(canonical.get("qte")),
                service_id=service_id,
                cost=None,
            )
        )

        key = (import_batch.id, parsed_fecha.date(), item.id, service_id)
        existing = normalized_cache.get(key)
        if existing is None:
            existing = import_repository.get_daily_consumption(
                db,
                import_batch_id=import_batch.id,
                consumption_date=parsed_fecha.date(),
                item_id=item.id,
                service_id=service_id,
            )
            normalized_cache[key] = existing

        if existing is None:
            existing = import_repository.create_daily_consumption(
                db,
                import_batch_id=import_batch.id,
                consumption_date=parsed_fecha.date(),
                item_id=item.id,
                idarticulo=his_article_id,
                service_id=service_id,
                total_quantity=parsed_qte,
            )
            normalized_cache[key] = existing
            normalized_rows_inserted += 1
        else:
            if not existing.idarticulo:
                existing.idarticulo = his_article_id
            existing.total_quantity = (existing.total_quantity or 0) + parsed_qte

    consumptions_rows_inserted = import_repository.add_consumptions_rows(db, consumptions_rows_to_insert)
    # raw_data must remain article-only; consumptions are stored in consumptions_data and daily_consumptions.
    raw_rows_inserted = 0
    status = _determine_status(consumptions_rows_inserted, skipped_rows)

    summary_payload = {
        "import_batch_id": import_batch.id,
        "status": status,
        "file_name": file_name,
        "file_size": len(file_bytes),
        "raw_rows_inserted": raw_rows_inserted,
        "normalized_rows_inserted": normalized_rows_inserted,
        "skipped_rows": skipped_rows,
        "invalid_fecha_count": invalid_fecha_count,
        "invalid_qte_count": invalid_qte_count,
        "normalized_rows_count": normalized_rows_inserted,
        "skipped_rows_count": skipped_rows,
        "errors_sample": [sample.model_dump() for sample in errors_sample],
        "rejected_columns": rejected_columns,
        **base_analysis,
    }

    import_repository.create_audit_log(
        db,
        user_id=imported_by_user_id,
        action="IMPORT_FILE",
        entity_type="import_batches",
        entity_id=str(import_batch.id),
        description=f"Imported file '{file_name}' with {consumptions_rows_inserted} consumptions rows.",
        metadata=summary_payload,
        ip_address=ip_address,
        user_agent=user_agent,
    )

    db.commit()
    return ImportSummary(**summary_payload)


def get_import_batches(db: Session, *, page: int, page_size: int) -> tuple[list[ImportBatch], int]:
    offset = (page - 1) * page_size
    rows = import_repository.list_import_batches(db, offset=offset, limit=page_size)
    total = import_repository.count_import_batches(db)
    return rows, total


def get_import_batches_with_offset(db: Session, *, offset: int, limit: int) -> list[ImportBatch]:
    return import_repository.list_import_batches(db, offset=offset, limit=limit)


def get_import_batch_or_404(db: Session, import_batch_id: int) -> ImportBatch:
    import_batch = import_repository.get_import_batch(db, import_batch_id)
    if import_batch is None:
        raise AppException(f"Import batch {import_batch_id} not found.", status_code=404)
    return import_batch


def get_raw_data_page(
    db: Session,
    *,
    import_batch_id: int,
    page: int,
    page_size: int,
) -> tuple[list[RawData], int]:
    get_import_batch_or_404(db, import_batch_id)
    offset = (page - 1) * page_size
    rows = import_repository.get_raw_rows_by_batch(
        db,
        import_batch_id=import_batch_id,
        offset=offset,
        limit=page_size,
    )
    total = import_repository.count_raw_rows_by_batch(db, import_batch_id)
    return rows, total


def get_import_analysis(db: Session, import_batch_id: int) -> ImportSummary:
    import_batch = get_import_batch_or_404(db, import_batch_id)
    audit_log = import_repository.get_import_analysis_audit_log(db, import_batch_id)
    if audit_log and audit_log.metadata_:
        payload = dict(audit_log.metadata_)
        payload["import_batch_id"] = import_batch.id
        payload["file_name"] = import_batch.file_name
        return ImportSummary(**payload)

    fallback = FileAnalysisSummary(
        total_rows=import_batch.rows_count,
        total_columns=0,
        detected_columns=[],
        missing_values_total=0,
        missing_values_by_column=[],
        duplicated_rows_count=0,
        invalid_fecha_count=0,
        invalid_qte_count=0,
        normalized_rows_count=0,
        skipped_rows_count=0,
        errors_sample=[],
    )
    return ImportSummary(
        import_batch_id=import_batch.id,
        status="partial_success",
        file_name=import_batch.file_name,
        raw_rows_inserted=import_batch.rows_count,
        normalized_rows_inserted=0,
        skipped_rows=import_batch.rows_count,
        **fallback.model_dump(),
    )


def _build_default_article_analysis_payload(import_batch: ImportBatch) -> dict[str, Any]:
    return {
        "import_batch_id": import_batch.id,
        "status": "partial_success",
        "file_name": import_batch.file_name,
        "file_size": 0,
        "rows_count": import_batch.rows_count,
        "columns_count": 0,
        "detected_columns": [],
        "missing_values_total": 0,
        "missing_values_by_column": [],
        "duplicated_idarticulo_count": 0,
        "conflicting_idarticulo_count": 0,
        "total_empty_values": 0,
        "rejected_columns": [],
        "rejected_rows": {
            "missing_idarticulo_and_article_count": 0,
            "missing_idarticulo_count": 0,
            "missing_article_count": 0,
            "sample_missing_idarticulo_rows": [],
            "sample_missing_article_rows": [],
            "empty_idarticulo": 0,
            "empty_article": 0,
        },
        "head_preview": [],
        "raw_head": [],
        "raw_rows_inserted": import_batch.rows_count,
        "article_items_inserted": 0,
        "article_items_updated": 0,
        "skipped_article_rows": import_batch.rows_count,
    }


def get_import_analysis_payload(db: Session, import_batch_id: int) -> dict[str, Any]:
    import_batch = get_import_batch_or_404(db, import_batch_id)
    audit_log = import_repository.get_import_analysis_audit_log(db, import_batch_id)
    payload = _build_default_article_analysis_payload(import_batch)

    if audit_log and audit_log.metadata_:
        metadata_payload = dict(audit_log.metadata_)
        if audit_log.action == "IMPORT_ARTICLE_DATABASE":
            payload.update(metadata_payload)
        else:
            payload["status"] = str(metadata_payload.get("status") or payload["status"])
            payload["raw_rows_inserted"] = int(
                metadata_payload.get("raw_rows_inserted") or payload["raw_rows_inserted"]
            )
            detected_columns = metadata_payload.get("detected_columns")
            payload["detected_columns"] = (
                [str(column) for column in detected_columns] if isinstance(detected_columns, list) else []
            )
            payload["rows_count"] = int(
                metadata_payload.get("rows_count")
                or metadata_payload.get("total_rows")
                or payload["rows_count"]
            )
            payload["columns_count"] = int(
                metadata_payload.get("columns_count")
                or metadata_payload.get("total_columns")
                or payload["columns_count"]
            )
            payload["missing_values_total"] = int(
                metadata_payload.get("missing_values_total") or payload["missing_values_total"]
            )
            missing_values_by_column = metadata_payload.get("missing_values_by_column")
            if isinstance(missing_values_by_column, list):
                payload["missing_values_by_column"] = missing_values_by_column
            payload["duplicated_idarticulo_count"] = int(
                metadata_payload.get("duplicated_idarticulo_count")
                or metadata_payload.get("duplicated_rows_count")
                or payload["duplicated_idarticulo_count"]
            )
            payload["total_empty_values"] = int(
                metadata_payload.get("total_empty_values")
                or metadata_payload.get("missing_values_total")
                or payload["total_empty_values"]
            )
            payload["rejected_columns"] = build_consumption_rejected_columns(payload["detected_columns"])
            payload["skipped_article_rows"] = int(
                metadata_payload.get("skipped_article_rows")
                or metadata_payload.get("skipped_rows")
                or payload["skipped_article_rows"]
            )

    payload["import_batch_id"] = import_batch.id
    payload["file_name"] = import_batch.file_name
    payload["rows_count"] = int(payload.get("rows_count") or payload.get("total_rows") or import_batch.rows_count)
    payload["columns_count"] = int(payload.get("columns_count") or payload.get("total_columns") or 0)
    payload["duplicated_idarticulo_count"] = int(
        payload.get("duplicated_idarticulo_count") or payload.get("duplicated_rows_count") or 0
    )
    payload["file_size"] = int(payload.get("file_size") or 0)
    payload["missing_values_total"] = int(payload.get("missing_values_total") or 0)
    payload["total_empty_values"] = int(payload.get("total_empty_values") or payload["missing_values_total"])
    payload["raw_rows_inserted"] = int(payload.get("raw_rows_inserted") or import_batch.rows_count)
    payload["article_items_inserted"] = int(payload.get("article_items_inserted") or 0)
    payload["article_items_updated"] = int(payload.get("article_items_updated") or 0)
    payload["skipped_article_rows"] = int(payload.get("skipped_article_rows") or 0)

    if "rejected_rows" not in payload or not isinstance(payload["rejected_rows"], dict):
        payload["rejected_rows"] = {}
    rejected_rows = payload["rejected_rows"]
    rejected_rows["missing_idarticulo_and_article_count"] = int(
        rejected_rows.get("missing_idarticulo_and_article_count") or 0
    )
    rejected_rows["missing_idarticulo_count"] = int(
        rejected_rows.get("missing_idarticulo_count") or rejected_rows.get("empty_idarticulo") or 0
    )
    rejected_rows["missing_article_count"] = int(
        rejected_rows.get("missing_article_count") or rejected_rows.get("empty_article") or 0
    )
    if not isinstance(rejected_rows.get("sample_missing_idarticulo_rows"), list):
        rejected_rows["sample_missing_idarticulo_rows"] = []
    if not isinstance(rejected_rows.get("sample_missing_article_rows"), list):
        rejected_rows["sample_missing_article_rows"] = []
    # Legacy aliases kept in response for backward compatibility.
    rejected_rows["empty_idarticulo"] = rejected_rows["missing_idarticulo_count"]
    rejected_rows["empty_article"] = rejected_rows["missing_article_count"]

    head_preview = payload.get("head_preview")
    if not isinstance(head_preview, list):
        raw_head = payload.get("raw_head")
        head_preview = raw_head if isinstance(raw_head, list) else []
    payload["head_preview"] = head_preview
    # Legacy alias kept in response for backward compatibility.
    payload["raw_head"] = head_preview

    payload.setdefault("status", "partial_success")
    payload.setdefault("detected_columns", [])
    payload.setdefault("missing_values_by_column", [])
    payload.setdefault("rejected_columns", [])
    payload.setdefault("conflicting_idarticulo_count", 0)
    return payload
