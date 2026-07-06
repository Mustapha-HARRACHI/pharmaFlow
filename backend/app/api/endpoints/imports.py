from __future__ import annotations

from io import BytesIO
from typing import Annotated

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.imports import (
    ImportAnalysisSummary,
    ImportClass,
    ImportErrorItem,
    ImportExecutionResponse,
    ImportStatus,
    ImportValidationResponse,
)
from app.services import import_service, import_validation_service


router = APIRouter(prefix="/imports")

INVALID_FORMAT_MESSAGE = "Format invalide. Seuls les fichiers .xlsx sont acceptés."
UNREADABLE_FILE_MESSAGE = "Impossible de lire le fichier Excel."


class ExcelUploadReadError(ValueError):
    def __init__(self, message: str, *, file_size_bytes: int) -> None:
        super().__init__(message)
        self.file_size_bytes = file_size_bytes


@router.post("/articles/validate", response_model=ImportValidationResponse)
async def validate_articles_import(
    file: Annotated[UploadFile, File()],
) -> ImportValidationResponse:
    return await _validate_import_upload(file, ImportClass.articles)


@router.post("/consommations/validate", response_model=ImportValidationResponse)
async def validate_consommations_import(
    file: Annotated[UploadFile, File()],
) -> ImportValidationResponse:
    return await _validate_import_upload(file, ImportClass.consommations)


@router.post("/articles", response_model=ImportExecutionResponse)
async def import_articles(
    file: Annotated[UploadFile, File()],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ImportExecutionResponse:
    return await _execute_import_upload(file, db, ImportClass.articles, current_user)


@router.post("/consommations", response_model=ImportExecutionResponse)
async def import_consommations(
    file: Annotated[UploadFile, File()],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ImportExecutionResponse:
    if not import_service.has_articles_for_consumption_import(db):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=import_service.CONSUMMATIONS_REQUIRE_ARTICLES_MESSAGE,
        )
    return await _execute_import_upload(file, db, ImportClass.consommations, current_user)


async def _validate_import_upload(
    upload_file: UploadFile,
    import_class: ImportClass,
) -> ImportValidationResponse:
    file_name = upload_file.filename or "uploaded.xlsx"
    if not _validate_upload_extension(file_name):
        return _build_failed_validation_response(
            import_class=import_class,
            file_name=file_name,
            file_size_bytes=0,
            message=INVALID_FORMAT_MESSAGE,
        )

    try:
        df, file_name, file_size_bytes = await _read_excel_upload(upload_file)
    except ValueError as exc:
        return _build_failed_validation_response(
            import_class=import_class,
            file_name=file_name,
            file_size_bytes=getattr(exc, "file_size_bytes", 0),
            message=str(exc),
        )

    return import_validation_service.validate_dataframe(
        df,
        file_name=file_name,
        file_size_bytes=file_size_bytes,
        import_class=import_class,
    )


async def _execute_import_upload(
    upload_file: UploadFile,
    db: Session,
    import_class: ImportClass,
    current_user: User,
) -> ImportExecutionResponse:
    file_name = upload_file.filename or "uploaded.xlsx"
    if not _validate_upload_extension(file_name):
        return _build_failed_execution_response(
            import_class=import_class,
            file_name=file_name,
            file_size_bytes=0,
            message=INVALID_FORMAT_MESSAGE,
        )

    try:
        df, file_name, file_size_bytes = await _read_excel_upload(upload_file)
    except ValueError as exc:
        return _build_failed_execution_response(
            import_class=import_class,
            file_name=file_name,
            file_size_bytes=getattr(exc, "file_size_bytes", 0),
            message=str(exc),
        )

    return import_service.run_import_pipeline_from_dataframe(
        db,
        df,
        import_class=import_class,
        file_name=file_name,
        file_size_bytes=file_size_bytes,
        id_user=current_user.id_user,
    )


async def _read_upload_file_bytes(upload_file: UploadFile) -> bytes:
    return await upload_file.read()


async def _read_excel_upload(upload_file: UploadFile) -> tuple[pd.DataFrame, str, int]:
    file_name = upload_file.filename or "uploaded.xlsx"
    file_bytes = await _read_upload_file_bytes(upload_file)
    try:
        df = pd.read_excel(BytesIO(file_bytes))
    except Exception as exc:
        raise ExcelUploadReadError(UNREADABLE_FILE_MESSAGE, file_size_bytes=len(file_bytes)) from exc

    return df, file_name, len(file_bytes)


def _validate_upload_extension(file_name: str) -> bool:
    return import_validation_service.is_xlsx_file(file_name)


def _build_failed_validation_response(
    *,
    import_class: ImportClass,
    file_name: str,
    file_size_bytes: int,
    message: str,
) -> ImportValidationResponse:
    summary = _build_failed_summary(
        import_class=import_class,
        file_name=file_name,
        file_size_bytes=file_size_bytes,
        message=message,
    )
    return ImportValidationResponse(is_valid=False, summary=summary)


def _build_failed_execution_response(
    *,
    import_class: ImportClass,
    file_name: str,
    file_size_bytes: int,
    message: str,
) -> ImportExecutionResponse:
    summary = _build_failed_summary(
        import_class=import_class,
        file_name=file_name,
        file_size_bytes=file_size_bytes,
        message=message,
    )
    return ImportExecutionResponse(success=False, summary=summary)


def _build_failed_summary(
    *,
    import_class: ImportClass,
    file_name: str,
    file_size_bytes: int,
    message: str,
) -> ImportAnalysisSummary:
    return ImportAnalysisSummary(
        file_name=file_name,
        file_size_bytes=file_size_bytes,
        import_class=import_class,
        status=ImportStatus.failed,
        rows_total=0,
        rows_accepted=0,
        rows_rejected=0,
        errors=[ImportErrorItem(message=message)],
        message=message,
    )
