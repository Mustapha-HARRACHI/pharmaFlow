from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_permission
from app.core.database import get_db
from app.core.roles import can_access_traceability
from app.models.user import User
from app.schemas.audit_logs import AuditLogListResponse
from app.services import audit_log_service


router = APIRouter(prefix="/audit-logs")
TraceabilityReader = Annotated[User, Depends(require_permission(can_access_traceability))]
DatabaseSession = Annotated[Session, Depends(get_db)]


@router.get("", response_model=AuditLogListResponse)
def list_audit_logs(
    _current_user: TraceabilityReader,
    db: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=audit_log_service.MAX_LIMIT)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AuditLogListResponse:
    return audit_log_service.list_audit_logs(db, limit=limit, offset=offset)
