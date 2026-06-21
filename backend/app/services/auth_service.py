from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    get_password_hash,
    verify_access_token,
    verify_password,
)
from app.models.user import User
from app.repositories import user_repository
from app.schemas.auth import (
    AccessLevel,
    AuthLoginResponse,
    AuthUser,
    ChangePasswordRequest,
    ChangePasswordResponse,
)


INVALID_CREDENTIALS_MESSAGE = "Identifiants incorrects"

ROLE_DETAILS: dict[str, tuple[str, AccessLevel]] = {
    "admin": ("Administrateur système", "admin"),
    "chef_service": ("Chef de service", "complete"),
    "assistant": ("Assistant stock", "partial"),
}


class InvalidCredentialsError(ValueError):
    pass


class InvalidTokenError(ValueError):
    pass


class PasswordChangeError(ValueError):
    pass


def build_auth_user(user: User) -> AuthUser:
    role_label, access_level = ROLE_DETAILS.get(user.role, (user.role, "partial"))
    return AuthUser(
        id_user=user.id_user,
        username=user.username,
        email=user.email,
        role=user.role,
        role_label=role_label,
        access_level=access_level,
        derniere_connexion=user.derniere_connexion,
    )


def authenticate_user(
    db: Session,
    *,
    identifier: str,
    password: str,
) -> AuthLoginResponse:
    user = user_repository.get_by_identifier(db, identifier)
    if user is None or not verify_password(password, user.hashed_password):
        raise InvalidCredentialsError(INVALID_CREDENTIALS_MESSAGE)

    user_repository.update_last_login(db, user)
    access_token = create_access_token(subject=str(user.id_user))
    return AuthLoginResponse(
        access_token=access_token,
        user=build_auth_user(user),
    )


def resolve_current_user(db: Session, token: str) -> User:
    try:
        payload = verify_access_token(token)
        subject = payload.get("sub")
        if not isinstance(subject, str):
            raise InvalidTokenError("Jeton invalide")
        id_user = int(subject)
    except (TypeError, ValueError) as exc:
        raise InvalidTokenError("Jeton invalide") from exc

    if id_user <= 0:
        raise InvalidTokenError("Jeton invalide")

    user = user_repository.get_by_id(db, id_user)
    if user is None:
        raise InvalidTokenError("Jeton invalide")
    return user


def change_current_user_password(
    db: Session,
    *,
    current_user: User,
    payload: ChangePasswordRequest,
) -> ChangePasswordResponse:
    current_password = payload.current_password or ""
    new_password = payload.new_password or ""
    confirm_password = payload.confirm_password or ""

    if not current_password:
        raise PasswordChangeError("Le mot de passe actuel est requis.")
    if not new_password:
        raise PasswordChangeError("Le nouveau mot de passe est requis.")
    if not confirm_password:
        raise PasswordChangeError(
            "La confirmation du nouveau mot de passe est requise."
        )
    if len(new_password) < 8:
        raise PasswordChangeError(
            "Le nouveau mot de passe doit contenir au moins 8 caractères."
        )
    if new_password != confirm_password:
        raise PasswordChangeError("La confirmation du mot de passe ne correspond pas.")
    if new_password == current_password:
        raise PasswordChangeError(
            "Le nouveau mot de passe doit être différent du mot de passe actuel."
        )
    if current_user.hashed_password is None or not verify_password(
        current_password,
        current_user.hashed_password,
    ):
        raise PasswordChangeError("Mot de passe actuel incorrect.")

    current_user.hashed_password = get_password_hash(new_password)
    user_repository.save(db, current_user)
    return ChangePasswordResponse()
