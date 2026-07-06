from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_permission
from app.core.database import get_db
from app.core.roles import can_access_global_export
from app.models.user import User
from app.services import export_service


router = APIRouter(prefix="/exports")
GlobalExportUser = Annotated[User, Depends(require_permission(can_access_global_export))]


@router.get("/database-xlsx")
def export_database_xlsx(
    _current_user: GlobalExportUser,
    db: Annotated[Session, Depends(get_db)],
) -> StreamingResponse:
    try:
        output = export_service.build_database_xlsx_export(db)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Impossible de générer l’export XLSX.",
        ) from exc

    filename = export_service.build_database_xlsx_filename()
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
    }
    return StreamingResponse(
        output,
        media_type=export_service.EXPORT_CONTENT_TYPE,
        headers=headers,
    )
