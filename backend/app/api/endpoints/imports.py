from __future__ import annotations

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.imports import ImportBatchRead, ImportSummary, RawDataPage
from app.services import import_service

router = APIRouter(prefix="/imports")


@router.post("/consumptions", response_model=ImportSummary)
def import_consumptions_file(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> ImportSummary:
    return import_service.import_consumptions_excel(
        db,
        upload_file=file,
        imported_by_user_id=None,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


@router.get("", response_model=list[ImportBatchRead])
def list_import_batches(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[ImportBatchRead]:
    rows, _ = import_service.get_import_batches(db, page=page, page_size=page_size)
    return [ImportBatchRead.model_validate(row) for row in rows]


@router.get("/{import_batch_id}", response_model=ImportBatchRead)
def get_import_batch(
    import_batch_id: int,
    db: Session = Depends(get_db),
) -> ImportBatchRead:
    row = import_service.get_import_batch_or_404(db, import_batch_id)
    return ImportBatchRead.model_validate(row)


@router.get("/{import_batch_id}/raw-data", response_model=RawDataPage)
def list_import_batch_raw_data(
    import_batch_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> RawDataPage:
    rows, total = import_service.get_raw_data_page(
        db,
        import_batch_id=import_batch_id,
        page=page,
        page_size=page_size,
    )
    return RawDataPage(
        import_batch_id=import_batch_id,
        total=total,
        page=page,
        page_size=page_size,
        items=rows,
    )


@router.get("/{import_batch_id}/analysis", response_model=ImportSummary)
def get_import_batch_analysis(
    import_batch_id: int,
    db: Session = Depends(get_db),
) -> ImportSummary:
    return import_service.get_import_analysis(db, import_batch_id)
