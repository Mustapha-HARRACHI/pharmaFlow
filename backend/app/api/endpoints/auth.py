from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthLoginRequest,
    AuthLoginResponse,
    AuthLogoutResponse,
    AuthProfileUpdateRequest,
    AuthUser,
    ChangePasswordRequest,
    ChangePasswordResponse,
)
from app.services import auth_service


router = APIRouter(prefix="/auth")


@router.post("/login", response_model=AuthLoginResponse)
def login(
    request: AuthLoginRequest,
    db: Annotated[Session, Depends(get_db)],
) -> AuthLoginResponse:
    try:
        return auth_service.authenticate_user(
            db,
            identifier=request.identifier,
            password=request.password,
        )
    except auth_service.InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=auth_service.INVALID_CREDENTIALS_MESSAGE,
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


@router.get("/me", response_model=AuthUser)
def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> AuthUser:
    return auth_service.build_auth_user(current_user)


@router.patch("/profile", response_model=AuthUser)
def update_profile(
    request: AuthProfileUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthUser:
    return auth_service.update_current_user_profile(
        db,
        current_user=current_user,
        payload=request,
    )


@router.post("/avatar", response_model=AuthUser)
async def upload_avatar(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    avatar: Annotated[UploadFile, File()],
) -> AuthUser:
    try:
        return auth_service.update_current_user_avatar(
            db,
            current_user=current_user,
            file_bytes=await avatar.read(),
        )
    except auth_service.AvatarUploadError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.delete("/avatar", response_model=AuthUser)
def delete_avatar(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthUser:
    return auth_service.delete_current_user_avatar(
        db,
        current_user=current_user,
    )


@router.post("/logout", response_model=AuthLogoutResponse)
def logout(
    _current_user: Annotated[User, Depends(get_current_user)],
) -> AuthLogoutResponse:
    return AuthLogoutResponse()


@router.patch("/password", response_model=ChangePasswordResponse)
def change_password(
    request: ChangePasswordRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ChangePasswordResponse:
    try:
        return auth_service.change_current_user_password(
            db,
            current_user=current_user,
            payload=request,
        )
    except auth_service.PasswordChangeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
