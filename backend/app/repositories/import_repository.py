from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models import (
    ArticleItem,
    AuditLog,
    ConsumptionData,
    DailyConsumption,
    ImportBatch,
    RawData,
    Service,
)


def create_import_batch(
    db: Session,
    *,
    file_name: str,
    rows_count: int,
    imported_by_user_id: int | None,
) -> ImportBatch:
    batch = ImportBatch(
        file_name=file_name,
        rows_count=rows_count,
        imported_by_user_id=imported_by_user_id,
    )
    db.add(batch)
    db.flush()
    return batch


def create_audit_log(
    db: Session,
    *,
    user_id: int | None,
    action: str,
    entity_type: str,
    entity_id: str,
    description: str,
    metadata: dict[str, Any] | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AuditLog:
    log = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        description=description,
        metadata_=metadata,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.add(log)
    db.flush()
    return log


def add_raw_rows(db: Session, raw_rows: Iterable[RawData]) -> int:
    rows = list(raw_rows)
    if rows:
        db.add_all(rows)
    return len(rows)


def add_consumptions_rows(db: Session, consumptions_rows: Iterable[ConsumptionData]) -> int:
    rows = list(consumptions_rows)
    if rows:
        db.add_all(rows)
    return len(rows)


def get_article_item_by_his_id(db: Session, his_article_id: str) -> ArticleItem | None:
    return db.scalar(select(ArticleItem).where(ArticleItem.his_article_id == his_article_id))


def create_article_item(
    db: Session,
    *,
    his_article_id: str,
    name: str,
    family_code: int | None,
    lot: str | None = None,
    date_permp: date | None = None,
    date_1er_entree: date | None = None,
    stock: Decimal | None = None,
) -> ArticleItem:
    item = ArticleItem(
        his_article_id=his_article_id,
        name=name,
        family_code=family_code,
        lot=lot,
        date_permp=date_permp,
        date_1er_entree=date_1er_entree,
        stock=stock,
    )
    db.add(item)
    db.flush()
    return item


def get_service_by_name(db: Session, name: str) -> Service | None:
    return db.scalar(select(Service).where(Service.name == name))


def create_service(db: Session, name: str) -> Service:
    service = Service(name=name)
    db.add(service)
    db.flush()
    return service


def get_daily_consumption(
    db: Session,
    *,
    import_batch_id: int | None,
    consumption_date: date,
    item_id: int,
    service_id: int | None,
) -> DailyConsumption | None:
    stmt: Select[tuple[DailyConsumption]] = select(DailyConsumption).where(
        DailyConsumption.import_batch_id == import_batch_id,
        DailyConsumption.consumption_date == consumption_date,
        DailyConsumption.item_id == item_id,
        DailyConsumption.service_id == service_id,
    )
    return db.scalar(stmt)


def create_daily_consumption(
    db: Session,
    *,
    import_batch_id: int | None,
    consumption_date: date,
    item_id: int,
    idarticulo: str | None,
    service_id: int | None,
    total_quantity: Decimal,
) -> DailyConsumption:
    row = DailyConsumption(
        import_batch_id=import_batch_id,
        consumption_date=consumption_date,
        item_id=item_id,
        idarticulo=idarticulo,
        service_id=service_id,
        total_quantity=total_quantity,
    )
    db.add(row)
    db.flush()
    return row


def list_import_batches(db: Session, *, offset: int, limit: int) -> list[ImportBatch]:
    stmt = (
        select(ImportBatch)
        .order_by(ImportBatch.imported_at.desc(), ImportBatch.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def get_import_batch(db: Session, import_batch_id: int) -> ImportBatch | None:
    return db.get(ImportBatch, import_batch_id)


def count_import_batches(db: Session) -> int:
    return int(db.scalar(select(func.count(ImportBatch.id))) or 0)


def count_raw_rows_by_batch(db: Session, import_batch_id: int) -> int:
    return int(
        db.scalar(select(func.count(RawData.id)).where(RawData.import_batch_id == import_batch_id))
        or 0
    )


def get_raw_rows_by_batch(
    db: Session,
    *,
    import_batch_id: int,
    offset: int,
    limit: int,
) -> list[RawData]:
    stmt = (
        select(RawData)
        .where(RawData.import_batch_id == import_batch_id)
        .order_by(RawData.id.asc())
        .offset(offset)
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def get_import_analysis_audit_log(db: Session, import_batch_id: int) -> AuditLog | None:
    stmt = (
        select(AuditLog)
        .where(
            AuditLog.action.in_(["IMPORT_FILE", "IMPORT_ARTICLE_DATABASE"]),
            AuditLog.entity_type == "import_batches",
            AuditLog.entity_id == str(import_batch_id),
        )
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def get_article_import_analysis_audit_log(db: Session, import_batch_id: int) -> AuditLog | None:
    stmt = (
        select(AuditLog)
        .where(
            AuditLog.action == "IMPORT_ARTICLE_DATABASE",
            AuditLog.entity_type == "import_batches",
            AuditLog.entity_id == str(import_batch_id),
        )
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(1)
    )
    return db.scalar(stmt)
