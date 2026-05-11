from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppException
from app.schemas.exports import DailyConsumptionsSummary, DatabaseTableSummary, RawDataSummary
from app.services import export_service

router = APIRouter(prefix="/exports")


def _csv_response(content: str, filename: str) -> Response:
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/raw-data/summary", response_model=RawDataSummary)
def get_raw_data_summary(db: Session = Depends(get_db)) -> RawDataSummary:
    payload = export_service.get_raw_data_summary(db)
    return RawDataSummary(**payload)


@router.get("/daily-consumptions/summary", response_model=DailyConsumptionsSummary)
def get_daily_consumptions_summary(db: Session = Depends(get_db)) -> DailyConsumptionsSummary:
    payload = export_service.get_daily_consumptions_summary(db)
    return DailyConsumptionsSummary(**payload)


@router.get("/raw-data")
def export_raw_data_csv(db: Session = Depends(get_db)) -> Response:
    content = export_service.export_raw_data_csv(db)
    filename = f"raw_data_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    return _csv_response(content, filename)


@router.get("/raw-data/{import_batch_id}")
def export_raw_data_by_batch_csv(import_batch_id: int, db: Session = Depends(get_db)) -> Response:
    try:
        export_service.ensure_import_batch_exists(db, import_batch_id)
    except ValueError as exc:
        raise AppException(str(exc), status_code=404) from exc
    content = export_service.export_raw_data_csv(db, import_batch_id=import_batch_id)
    filename = f"raw_data_batch_{import_batch_id}.csv"
    return _csv_response(content, filename)


@router.get("/daily-consumptions")
def export_daily_consumptions_csv(db: Session = Depends(get_db)) -> Response:
    content = export_service.export_daily_consumptions_csv(db)
    filename = f"daily_consumptions_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    return _csv_response(content, filename)


@router.get("/daily-consumptions/{import_batch_id}")
def export_daily_consumptions_by_batch_csv(import_batch_id: int, db: Session = Depends(get_db)) -> Response:
    try:
        export_service.ensure_import_batch_exists(db, import_batch_id)
    except ValueError as exc:
        raise AppException(str(exc), status_code=404) from exc
    content = export_service.export_daily_consumptions_csv(db, import_batch_id=import_batch_id)
    filename = f"daily_consumptions_batch_{import_batch_id}.csv"
    return _csv_response(content, filename)


@router.get("/database-summary", response_model=list[DatabaseTableSummary])
def get_database_summary(db: Session = Depends(get_db)) -> list[DatabaseTableSummary]:
    payload = export_service.get_database_summary(db)
    return [DatabaseTableSummary(**row) for row in payload]


@router.get("/database.zip")
def export_database_zip(db: Session = Depends(get_db)) -> Response:
    content = export_service.export_database_zip(db)
    filename = f"pharmaflow_database_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.zip"
    return Response(
        content=content,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
