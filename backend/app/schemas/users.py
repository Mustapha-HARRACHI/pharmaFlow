from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.auth import AuthUser


UserRole = Literal[
    "admin_si",
    "pharmacien_hospitalier",
    "preparateur",
    "responsable_logistique",
    "admin",
    "chef_service",
    "assistant",
    "Administrateur SI",
    "Administrateur système",
    "Pharmacien hospitalier",
    "Préparateur",
    "Preparateur",
    "Responsable logistique",
]


class UserResponse(AuthUser):
    """Safe user representation for administration endpoints."""


class UserCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    username: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=3, max_length=255)
    role: UserRole
    password: str = Field(min_length=8, max_length=255)


class UserUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    email: str | None = Field(default=None, min_length=3, max_length=255)
    role: UserRole | None = None
    password: str | None = Field(default=None, min_length=8, max_length=255)
