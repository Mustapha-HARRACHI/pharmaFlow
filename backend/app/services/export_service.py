from __future__ import annotations

import csv
from io import StringIO
from typing import Any

from sqlalchemy.orm import Session

from app.repositories import export_repository, import_repository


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
                "code_dci": row.code_dci,
                "dci": row.dci,
                "numero": row.numero,
                "fecha": row.fecha.isoformat() if row.fecha else "",
                "idarticulo": row.idarticulo,
                "familia": row.familia,
                "grupo": row.grupo,
                "subgrupo": row.subgrupo,
                "article": row.article,
                "qte": row.qte,
                "service": row.service,
                "created_at": row.created_at.isoformat(),
            }
        )
    headers = [
        "id",
        "import_batch_id",
        "code_dci",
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
