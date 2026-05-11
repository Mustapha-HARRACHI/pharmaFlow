from __future__ import annotations

import csv
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO, StringIO
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.repositories import export_repository, import_repository

SAFE_EXPORT_TABLES = (
    "import_batches",
    "raw_data",
    "consumptions_data",
    "article_items",
    "services",
    "daily_consumptions",
    "audit_logs",
)


def _to_csv(headers: list[str], rows: list[dict[str, Any]]) -> str:
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=headers)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buffer.getvalue()


def export_raw_data_csv(db: Session, *, import_batch_id: int | None = None) -> str:
    rows = export_repository.list_raw_data_rows(db, import_batch_id=import_batch_id)
    serialized = []
    for row in rows:
        serialized.append(
            {
                "id": row.id,
                "import_batch_id": row.import_batch_id,
                "depot": row.depot,
                "code_dci": row.code_dci,
                "dci": row.dci,
                "idarticulo": row.idarticulo,
                "familia": row.familia,
                "grupo": row.grupo,
                "subgrupo": row.subgrupo,
                "article": row.article,
                "lot": row.lot,
                "date_permp": row.date_permp,
                "date_1er_entree": row.date_1er_entree,
                "point_cmd": row.point_cmd,
                "stockminimo": row.stockminimo,
                "stockmaximo": row.stockmaximo,
                "stock": row.stock,
                "created_at": row.created_at.isoformat(),
            }
        )
    headers = [
        "id",
        "import_batch_id",
        "depot",
        "code_dci",
        "dci",
        "idarticulo",
        "familia",
        "grupo",
        "subgrupo",
        "article",
        "lot",
        "date_permp",
        "date_1er_entree",
        "point_cmd",
        "stockminimo",
        "stockmaximo",
        "stock",
        "created_at",
    ]
    return _to_csv(headers, serialized)


def export_daily_consumptions_csv(db: Session, *, import_batch_id: int | None = None) -> str:
    rows = export_repository.list_daily_consumption_rows(db, import_batch_id=import_batch_id)
    headers = [
        "id",
        "import_batch_id",
        "consumption_date",
        "item_id",
        "idarticulo",
        "item_his_article_id",
        "item_name",
        "service_id",
        "service_name",
        "total_quantity",
        "total_cost",
        "created_at",
        "updated_at",
    ]
    serialized = []
    for row in rows:
        serialized.append(
            {
                "id": row["id"],
                "import_batch_id": row["import_batch_id"],
                "consumption_date": row["consumption_date"].isoformat() if row["consumption_date"] else "",
                "item_id": row["item_id"],
                "idarticulo": row["idarticulo"],
                "item_his_article_id": row["his_article_id"],
                "item_name": row["name"],
                "service_id": row["service_id"],
                "service_name": row["service_name"],
                "total_quantity": str(row["total_quantity"]) if row["total_quantity"] is not None else "",
                "total_cost": str(row["total_cost"]) if row["total_cost"] is not None else "",
                "created_at": row["created_at"].isoformat() if row["created_at"] else "",
                "updated_at": row["updated_at"].isoformat() if row["updated_at"] else "",
            }
        )
    return _to_csv(headers, serialized)


def get_raw_data_summary(db: Session) -> dict[str, Any]:
    return export_repository.get_raw_data_summary(db)


def get_daily_consumptions_summary(db: Session) -> dict[str, Any]:
    return export_repository.get_daily_consumptions_summary(db)


def ensure_import_batch_exists(db: Session, import_batch_id: int) -> None:
    if import_repository.get_import_batch(db, import_batch_id) is None:
        raise ValueError(f"Import batch {import_batch_id} not found.")


def _serialize_csv_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def get_database_summary(db: Session) -> list[dict[str, Any]]:
    inspector = inspect(db.get_bind())
    available_tables = set(inspector.get_table_names())
    summary: list[dict[str, Any]] = []

    for table_name in SAFE_EXPORT_TABLES:
        if table_name not in available_tables:
            continue
        columns = [column["name"] for column in inspector.get_columns(table_name)]
        rows_count = int(db.execute(text(f'SELECT COUNT(*) FROM "{table_name}"')).scalar() or 0)
        summary.append(
            {
                "table_name": table_name,
                "columns_count": len(columns),
                "rows_count": rows_count,
                "columns": columns,
            }
        )
    return summary


def export_database_zip(db: Session) -> bytes:
    summary = get_database_summary(db)
    output = BytesIO()

    with ZipFile(output, mode="w", compression=ZIP_DEFLATED) as archive:
        for table in summary:
            table_name = table["table_name"]
            columns = table["columns"]
            result = db.execute(text(f'SELECT * FROM "{table_name}"')).mappings().all()
            csv_rows = []
            for row in result:
                csv_rows.append({column: _serialize_csv_value(row.get(column)) for column in columns})
            csv_content = _to_csv(columns, csv_rows)
            archive.writestr(f"{table_name}.csv", csv_content)

    output.seek(0)
    return output.read()
