from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_roles
from app.core.database import get_db
from app.models.user import User
from app.schemas.users import UserCreate, UserResponse, UserUpdate
from app.services import user_service


router = APIRouter(prefix="/users")
AdminUser = Annotated[User, Depends(require_roles("admin"))]
DatabaseSession = Annotated[Session, Depends(get_db)]


def _raise_service_error(exc: user_service.UserServiceError) -> None:
    if isinstance(exc, user_service.UserNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    if isinstance(exc, user_service.UserConflictError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    raise exc


@router.get("", response_model=list[UserResponse])
def list_users(
    _current_user: AdminUser,
    db: DatabaseSession,
) -> list[UserResponse]:
    return user_service.list_users(db)


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    _current_user: AdminUser,
    db: DatabaseSession,
) -> UserResponse:
    try:
        return user_service.create_user(db, payload)
    except user_service.UserServiceError as exc:
        _raise_service_error(exc)


@router.patch("/{id_user}", response_model=UserResponse)
def update_user(
    id_user: int,
    payload: UserUpdate,
    current_user: AdminUser,
    db: DatabaseSession,
) -> UserResponse:
    try:
        return user_service.update_user(
            db,
            id_user=id_user,
            payload=payload,
            current_user=current_user,
        )
    except user_service.UserServiceError as exc:
        _raise_service_error(exc)


@router.delete("/{id_user}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    id_user: int,
    current_user: AdminUser,
    db: DatabaseSession,
) -> Response:
    try:
        user_service.delete_user(
            db,
            id_user=id_user,
            current_user=current_user,
        )
    except user_service.UserServiceError as exc:
        _raise_service_error(exc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
