from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ArticleItem, ConsumptionData, DailyConsumption, ImportBatch, RawData, Service


def list_raw_data_rows(db: Session, *, import_batch_id: int | None = None) -> list[RawData]:
    stmt = select(RawData).order_by(RawData.id.asc())
    if import_batch_id is not None:
        stmt = stmt.where(RawData.import_batch_id == import_batch_id)
    return list(db.scalars(stmt).all())


def list_daily_consumption_rows(db: Session, *, import_batch_id: int | None = None) -> list[dict[str, Any]]:
    stmt = (
        select(
            DailyConsumption.id,
            DailyConsumption.import_batch_id,
            DailyConsumption.consumption_date,
            DailyConsumption.item_id,
            DailyConsumption.idarticulo,
            ArticleItem.his_article_id,
            ArticleItem.name,
            DailyConsumption.service_id,
            Service.name.label("service_name"),
            DailyConsumption.total_quantity,
            DailyConsumption.total_cost,
            DailyConsumption.created_at,
            DailyConsumption.updated_at,
        )
        .join(ArticleItem, ArticleItem.id == DailyConsumption.item_id)
        .outerjoin(Service, Service.id == DailyConsumption.service_id)
        .order_by(DailyConsumption.id.asc())
    )
    if import_batch_id is not None:
        stmt = stmt.where(DailyConsumption.import_batch_id == import_batch_id)
    rows = db.execute(stmt).all()
    return [dict(row._mapping) for row in rows]


def list_consumptions_data_rows(db: Session) -> list[ConsumptionData]:
    stmt = select(ConsumptionData).order_by(ConsumptionData.id.asc())
    return list(db.scalars(stmt).all())


def get_raw_data_summary(db: Session) -> dict[str, Any]:
    total_rows = int(db.scalar(select(func.count(RawData.id))) or 0)
    total_import_batches = int(db.scalar(select(func.count(ImportBatch.id))) or 0)
    min_fecha, max_fecha = db.execute(
        select(func.min(ConsumptionData.fecha), func.max(ConsumptionData.fecha))
    ).one()

    missing_columns = [
        "code_dci",
        "dci",
        "depot",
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
    ]
    missing_by_column: dict[str, int] = {}
    for column_name in missing_columns:
        column = getattr(RawData, column_name)
        stmt = select(func.count(RawData.id)).where((column.is_(None)) | (column == ""))
        missing_by_column[column_name] = int(db.scalar(stmt) or 0)

    return {
        "total_rows": total_rows,
        "total_import_batches": total_import_batches,
        "min_fecha": min_fecha,
        "max_fecha": max_fecha,
        "missing_values_by_column": missing_by_column,
    }


def get_daily_consumptions_summary(db: Session) -> dict[str, Any]:
    total_rows = int(db.scalar(select(func.count(DailyConsumption.id))) or 0)
    total_items = int(db.scalar(select(func.count(func.distinct(DailyConsumption.item_id)))) or 0)
    total_services = int(
        db.scalar(
            select(func.count(func.distinct(DailyConsumption.service_id))).where(
                DailyConsumption.service_id.is_not(None)
            )
        )
        or 0
    )
    total_quantity = db.scalar(select(func.coalesce(func.sum(DailyConsumption.total_quantity), 0)))
    min_date, max_date = db.execute(
        select(func.min(DailyConsumption.consumption_date), func.max(DailyConsumption.consumption_date))
    ).one()
    return {
        "total_rows": total_rows,
        "total_items": total_items,
        "total_services": total_services,
        "total_quantity": Decimal(total_quantity or 0),
        "min_consumption_date": min_date,
        "max_consumption_date": max_date,
    }
