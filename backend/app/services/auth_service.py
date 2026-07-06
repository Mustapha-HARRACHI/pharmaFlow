from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    get_password_hash,
    verify_access_token,
    verify_password,
)
from app.core.roles import get_access_level, get_role_label
from app.models.user import User
from app.repositories import user_repository
from app.schemas.auth import (
    AuthLoginResponse,
    AuthProfileUpdateRequest,
    AuthUser,
    ChangePasswordRequest,
    ChangePasswordResponse,
)


INVALID_CREDENTIALS_MESSAGE = "Identifiants incorrects"
INACTIVE_ACCOUNT_MESSAGE = "Compte utilisateur désactivé"
AVATAR_MAX_BYTES = 2 * 1024 * 1024
AVATAR_PUBLIC_PREFIX = "/static/uploads/avatars"
AVATAR_UPLOAD_DIR = (
    Path(__file__).resolve().parents[2] / "static" / "uploads" / "avatars"
)
AVATAR_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpg"),
    (b"RIFF", "webp"),
)

class InvalidCredentialsError(ValueError):
    pass


class InvalidTokenError(ValueError):
    pass


class PasswordChangeError(ValueError):
    pass


class AvatarUploadError(ValueError):
    pass


def build_auth_user(user: User) -> AuthUser:
    is_active = user.is_active is not False
    return AuthUser(
        id_user=user.id_user,
        username=user.username,
        display_name=user.display_name,
        email=user.email,
        role=user.role,
        role_label=get_role_label(user.role),
        access_level=get_access_level(user.role),
        is_active=is_active,
        derniere_connexion=user.derniere_connexion,
        avatar_url=user.avatar_path,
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
    if user.is_active is False:
        raise InvalidCredentialsError(INACTIVE_ACCOUNT_MESSAGE)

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
    if user is None or user.is_active is False:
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


def update_current_user_profile(
    db: Session,
    *,
    current_user: User,
    payload: AuthProfileUpdateRequest,
) -> AuthUser:
    display_name = payload.display_name.strip() if payload.display_name else None
    current_user.display_name = display_name or None
    saved_user = user_repository.save(db, current_user)
    return build_auth_user(saved_user)


def update_current_user_avatar(
    db: Session,
    *,
    current_user: User,
    file_bytes: bytes,
) -> AuthUser:
    extension = _detect_avatar_extension(file_bytes)
    file_name = f"avatar_{current_user.id_user}_{uuid4().hex}.{extension}"
    AVATAR_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    avatar_path = AVATAR_UPLOAD_DIR / file_name
    avatar_path.write_bytes(file_bytes)

    old_avatar_path = current_user.avatar_path
    current_user.avatar_path = f"{AVATAR_PUBLIC_PREFIX}/{file_name}"
    saved_user = user_repository.save(db, current_user)
    _delete_local_avatar(old_avatar_path)
    return build_auth_user(saved_user)


def delete_current_user_avatar(
    db: Session,
    *,
    current_user: User,
) -> AuthUser:
    old_avatar_path = current_user.avatar_path
    current_user.avatar_path = None
    saved_user = user_repository.save(db, current_user)
    _delete_local_avatar(old_avatar_path)
    return build_auth_user(saved_user)


def _detect_avatar_extension(file_bytes: bytes) -> str:
    if not file_bytes:
        raise AvatarUploadError("Le fichier avatar est requis.")
    if len(file_bytes) > AVATAR_MAX_BYTES:
        raise AvatarUploadError("L’avatar ne doit pas dépasser 2 Mo.")
    if (
        len(file_bytes) >= 12
        and file_bytes.startswith(b"RIFF")
        and file_bytes[8:12] == b"WEBP"
    ):
        return "webp"
    for signature, extension in AVATAR_SIGNATURES:
        if extension != "webp" and file_bytes.startswith(signature):
            return extension
    raise AvatarUploadError("Format d’avatar invalide. Utilisez PNG, JPG ou WEBP.")


def _delete_local_avatar(public_path: str | None) -> None:
    if not public_path or not public_path.startswith(f"{AVATAR_PUBLIC_PREFIX}/"):
        return

    file_name = public_path.removeprefix(f"{AVATAR_PUBLIC_PREFIX}/")
    if "/" in file_name or "\\" in file_name:
        return

    avatar_path = (AVATAR_UPLOAD_DIR / file_name).resolve()
    upload_dir = AVATAR_UPLOAD_DIR.resolve()
    if upload_dir not in avatar_path.parents:
        return

    try:
        avatar_path.unlink(missing_ok=True)
    except OSError:
        return
