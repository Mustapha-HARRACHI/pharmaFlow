from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.core.roles import (
    PHARMACIEN_HOSPITALIER,
    PREPARATEUR,
    RESPONSABLE_LOGISTIQUE,
    can_manage_non_admin_users,
    can_manage_users,
    is_admin_si,
    is_primary_admin_si,
    normalize_role,
)
from app.models.user import User
from app.repositories import user_repository
from app.schemas.users import UserCreate, UserResponse, UserUpdate
from app.services.auth_service import build_auth_user


class UserServiceError(Exception):
    pass


class UserNotFoundError(UserServiceError):
    pass


class UserConflictError(UserServiceError):
    pass


class UserPermissionError(UserServiceError):
    pass


def _safe_user(user: User) -> UserResponse:
    return UserResponse.model_validate(build_auth_user(user).model_dump())


def list_users(db: Session) -> list[UserResponse]:
    return [_safe_user(user) for user in user_repository.list_all(db)]


def _can_actor_manage_target(current_user: User, target_role: str) -> bool:
    if can_manage_users(current_user):
        return True
    return can_manage_non_admin_users(current_user) and normalize_role(target_role) != "admin_si"


def _is_admin_si_role(role: str) -> bool:
    return normalize_role(role) == "admin_si"


def _normalize_writable_role(role: str) -> str:
    normalized = normalize_role(role)
    if normalized not in {
        PHARMACIEN_HOSPITALIER,
        PREPARATEUR,
        RESPONSABLE_LOGISTIQUE,
    }:
        raise UserPermissionError("Ce rôle ne peut pas être attribué.")
    return normalized


def _raise_if_actor_cannot_manage_target(
    current_user: User,
    *,
    target_role: str,
    target_user: User | None = None,
) -> None:
    if is_primary_admin_si(target_user):
        raise UserPermissionError("L’Administrateur SI principal ne peut pas être modifié.")
    if not _can_actor_manage_target(current_user, target_role):
        raise UserPermissionError("Vous ne pouvez gérer que les utilisateurs non-admin.")


def _admin_si_count(db: Session) -> int:
    return user_repository.count_by_role(db, "admin") + user_repository.count_by_role(db, "admin_si")


def create_user(db: Session, payload: UserCreate, *, current_user: User) -> UserResponse:
    if _is_admin_si_role(payload.role):
        raise UserPermissionError("La création d’un Administrateur SI est interdite.")
    role = _normalize_writable_role(payload.role)
    _raise_if_actor_cannot_manage_target(current_user, target_role=role)
    if user_repository.get_by_username(db, payload.username) is not None:
        raise UserConflictError("Ce nom d’utilisateur est déjà utilisé.")
    if user_repository.get_by_email(db, payload.email) is not None:
        raise UserConflictError("Cette adresse e-mail est déjà utilisée.")

    try:
        user = user_repository.create(
            db,
            username=payload.username,
            email=payload.email,
            role=role,
            hashed_password=get_password_hash(payload.password),
        )
    except IntegrityError as exc:
        db.rollback()
        raise UserConflictError(
            "Le nom d’utilisateur ou l’adresse e-mail existe déjà."
        ) from exc
    return _safe_user(user)


def update_user(
    db: Session,
    *,
    id_user: int,
    payload: UserUpdate,
    current_user: User,
) -> UserResponse:
    user = user_repository.get_by_id(db, id_user)
    if user is None:
        raise UserNotFoundError("Utilisateur introuvable.")
    if payload.role is not None and _is_admin_si_role(payload.role):
        raise UserPermissionError("Le rôle Administrateur SI ne peut pas être attribué.")
    next_role = _normalize_writable_role(payload.role) if payload.role is not None else user.role
    _raise_if_actor_cannot_manage_target(
        current_user,
        target_role=next_role,
        target_user=user,
    )

    if payload.email is not None and payload.email != user.email:
        existing_user = user_repository.get_by_email(db, payload.email)
        if existing_user is not None and existing_user.id_user != user.id_user:
            raise UserConflictError("Cette adresse e-mail est déjà utilisée.")
        user.email = payload.email

    if payload.role is not None and payload.role != user.role:
        if (
            is_admin_si(user)
            and normalize_role(next_role) != "admin_si"
            and _admin_si_count(db) <= 1
        ):
            raise UserConflictError(
                "Le dernier Administrateur SI ne peut pas être rétrogradé."
            )
        user.role = next_role

    if payload.password is not None:
        user.hashed_password = get_password_hash(payload.password)

    try:
        saved_user = user_repository.save(db, user)
    except IntegrityError as exc:
        db.rollback()
        raise UserConflictError("Cette adresse e-mail est déjà utilisée.") from exc
    return _safe_user(saved_user)


def delete_user(
    db: Session,
    *,
    id_user: int,
    current_user: User,
) -> None:
    user = user_repository.get_by_id(db, id_user)
    if user is None:
        raise UserNotFoundError("Utilisateur introuvable.")
    if is_primary_admin_si(user):
        raise UserPermissionError("L’Administrateur SI principal ne peut pas être désactivé.")
    if user.id_user == current_user.id_user:
        raise UserConflictError("Vous ne pouvez pas désactiver votre propre compte.")
    _raise_if_actor_cannot_manage_target(
        current_user,
        target_role=user.role,
        target_user=user,
    )
    if (
        is_admin_si(user)
        and _admin_si_count(db) <= 1
    ):
        raise UserConflictError(
            "Le dernier Administrateur SI ne peut pas être désactivé."
        )

    try:
        user_repository.deactivate(db, user)
    except IntegrityError as exc:
        db.rollback()
        raise UserConflictError(
            "Cet utilisateur ne peut pas être désactivé car il est encore référencé."
        ) from exc
