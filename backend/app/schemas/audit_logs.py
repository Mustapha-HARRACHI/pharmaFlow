from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class AuditLogUser(BaseModel):
    id_user: int
    username: str
    email: str


class AuditLogRead(BaseModel):
    id_audit: int
    id_user: int | None
    user: AuditLogUser | None = None
    actor_label: str
    action: str
    date_action: datetime


class AuditLogListResponse(BaseModel):
    items: list[AuditLogRead]
    total: int
    limit: int
    offset: int
