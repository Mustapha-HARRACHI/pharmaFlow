from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.audit_log import AuditLog
from app.schemas.audit_logs import AuditLogListResponse, AuditLogRead, AuditLogUser


UNKNOWN_ACTOR_LABEL = "Utilisateur supprimé/inconnu"
SYSTEM_ACTOR_LABEL = "Système"
MAX_LIMIT = 200


def list_audit_logs(
    db: Session,
    *,
    limit: int,
    offset: int,
) -> AuditLogListResponse:
    safe_limit = min(max(limit, 1), MAX_LIMIT)
    safe_offset = max(offset, 0)
    total = int(db.scalar(select(func.count()).select_from(AuditLog)) or 0)
    statement = (
        select(AuditLog)
        .options(joinedload(AuditLog.user))
        .order_by(AuditLog.date_action.desc(), AuditLog.id_audit.desc())
        .offset(safe_offset)
        .limit(safe_limit)
    )
    logs = list(db.scalars(statement))

    return AuditLogListResponse(
        items=[_to_read_model(log) for log in logs],
        total=total,
        limit=safe_limit,
        offset=safe_offset,
    )


def _to_read_model(log: AuditLog) -> AuditLogRead:
    if log.user is None:
        actor_label = SYSTEM_ACTOR_LABEL if log.id_user is None else UNKNOWN_ACTOR_LABEL
        user = None
    else:
        actor_label = log.user.username
        user = AuditLogUser(
            id_user=log.user.id_user,
            username=log.user.username,
            email=log.user.email,
        )

    return AuditLogRead(
        id_audit=log.id_audit,
        id_user=log.id_user,
        user=user,
        actor_label=actor_label,
        action=log.action,
        date_action=log.date_action,
    )
