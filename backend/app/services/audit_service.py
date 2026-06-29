from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.user import User
from app.utils.logger import get_logger


logger = get_logger(__name__)


def log_user_action(
    db: Session,
    *,
    action: str,
    user: User | None = None,
    id_user: int | None = None,
    commit: bool = False,
) -> AuditLog | None:
    """Write a user action to audit_logs without blocking the business action."""
    actor_id = id_user if id_user is not None else getattr(user, "id_user", None)

    try:
        audit_log = AuditLog(id_user=actor_id, action=action)
        db.add(audit_log)
        if commit:
            db.commit()
            db.refresh(audit_log)
        else:
            db.flush()
        return audit_log
    except Exception as exc:
        if commit:
            db.rollback()
        logger.warning("Audit log write failed: %s", exc)
        return None
