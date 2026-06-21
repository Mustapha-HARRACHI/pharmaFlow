from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user, require_roles
from app.core.database import get_db
from app.models.user import User
from app.schemas.settings import AppConfiguration, AppConfigurationUpdate
from app.services import settings_service


router = APIRouter(prefix="/settings")
DatabaseSession = Annotated[Session, Depends(get_db)]
AuthenticatedUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(require_roles("admin"))]


@router.get("/configuration", response_model=AppConfiguration)
def get_configuration(
    _current_user: AuthenticatedUser,
    db: DatabaseSession,
) -> AppConfiguration:
    return settings_service.get_configuration(db)


@router.patch("/configuration", response_model=AppConfiguration)
def update_configuration(
    payload: AppConfigurationUpdate,
    current_user: AdminUser,
    db: DatabaseSession,
) -> AppConfiguration:
    return settings_service.update_configuration(
        db,
        payload=payload,
        current_user=current_user,
    )
