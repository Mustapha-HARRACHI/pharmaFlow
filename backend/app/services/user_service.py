from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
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


def _safe_user(user: User) -> UserResponse:
    return UserResponse.model_validate(build_auth_user(user).model_dump())


def list_users(db: Session) -> list[UserResponse]:
    return [_safe_user(user) for user in user_repository.list_all(db)]


def create_user(db: Session, payload: UserCreate) -> UserResponse:
    if user_repository.get_by_username(db, payload.username) is not None:
        raise UserConflictError("Ce nom d’utilisateur est déjà utilisé.")
    if user_repository.get_by_email(db, payload.email) is not None:
        raise UserConflictError("Cette adresse e-mail est déjà utilisée.")

    try:
        user = user_repository.create(
            db,
            username=payload.username,
            email=payload.email,
            role=payload.role,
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

    if payload.email is not None and payload.email != user.email:
        existing_user = user_repository.get_by_email(db, payload.email)
        if existing_user is not None and existing_user.id_user != user.id_user:
            raise UserConflictError("Cette adresse e-mail est déjà utilisée.")
        user.email = payload.email

    if payload.role is not None and payload.role != user.role:
        if (
            user.role == "admin"
            and payload.role != "admin"
            and user_repository.count_by_role(db, "admin") <= 1
        ):
            raise UserConflictError(
                "Le dernier administrateur ne peut pas être rétrogradé."
            )
        user.role = payload.role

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
    if user.id_user == current_user.id_user:
        raise UserConflictError("Vous ne pouvez pas supprimer votre propre compte.")
    if (
        user.role == "admin"
        and user_repository.count_by_role(db, "admin") <= 1
    ):
        raise UserConflictError(
            "Le dernier administrateur ne peut pas être supprimé."
        )

    try:
        user_repository.delete(db, user)
    except IntegrityError as exc:
        db.rollback()
        raise UserConflictError(
            "Cet utilisateur ne peut pas être supprimé car il est encore référencé."
        ) from exc
