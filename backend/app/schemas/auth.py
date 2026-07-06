from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


AccessLevel = Literal["admin", "complete", "partial", "readonly"]


class AuthLoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1)


class AuthUser(BaseModel):
    id_user: int
    username: str
    display_name: str | None = None
    email: str
    role: str
    role_label: str
    access_level: AccessLevel
    is_active: bool
    derniere_connexion: datetime | None
    avatar_url: str | None = None


class AuthLoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: AuthUser


class AuthLogoutResponse(BaseModel):
    ok: bool = True


class ChangePasswordRequest(BaseModel):
    current_password: str | None = None
    new_password: str | None = None
    confirm_password: str | None = None


class ChangePasswordResponse(BaseModel):
    message: str = "Mot de passe mis à jour avec succès."


class AuthProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    display_name: str | None = Field(default=None, max_length=255)
