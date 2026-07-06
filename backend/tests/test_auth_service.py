from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_roles
from app.core.security import get_password_hash
from app.models.user import User
from app.schemas.auth import AuthProfileUpdateRequest, ChangePasswordRequest
from app.services import auth_service


PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"


def make_user(
    *,
    id_user: int = 2,
    username: str = "chef_pharmacie",
    email: str = "chef.service@pharmaflow.local",
    role: str = "chef_service",
    hashed_password: str | None = None,
    display_name: str | None = None,
    avatar_path: str | None = None,
    is_active: bool = True,
) -> User:
    return User(
        id_user=id_user,
        username=username,
        email=email,
        role=role,
        hashed_password=hashed_password,
        derniere_connexion=None,
        display_name=display_name,
        avatar_path=avatar_path,
        is_active=is_active,
    )


def test_authenticate_user_returns_token_and_safe_role_details(monkeypatch) -> None:
    password = "service-test-password"
    user = make_user(hashed_password=get_password_hash(password))
    login_time = datetime(2026, 6, 20, 12, 0, tzinfo=timezone.utc)
    db = Mock(spec=Session)

    monkeypatch.setattr(
        auth_service.user_repository,
        "get_by_identifier",
        lambda received_db, identifier: user,
    )

    def update_last_login(received_db: Session, received_user: User) -> User:
        assert received_db is db
        received_user.derniere_connexion = login_time
        return received_user

    monkeypatch.setattr(
        auth_service.user_repository,
        "update_last_login",
        update_last_login,
    )
    monkeypatch.setattr(
        auth_service,
        "create_access_token",
        lambda subject: f"token-for-{subject}",
    )

    response = auth_service.authenticate_user(
        db,
        identifier=user.username,
        password=password,
    )

    assert response.access_token == "token-for-2"
    assert response.token_type == "bearer"
    assert response.user.id_user == user.id_user
    assert response.user.role_label == "Pharmacien hospitalier"
    assert response.user.access_level == "complete"
    assert response.user.derniere_connexion == login_time
    assert response.user.display_name is None
    assert response.user.avatar_url is None
    assert "hashed_password" not in response.user.model_dump()


@pytest.mark.parametrize(
    ("resolved_user", "password"),
    [
        (None, "wrong-password"),
        (make_user(hashed_password=None), "wrong-password"),
        (
            make_user(hashed_password=get_password_hash("correct-password")),
            "wrong-password",
        ),
    ],
)
def test_authenticate_user_rejects_invalid_credentials_without_updating_login(
    monkeypatch,
    resolved_user: User | None,
    password: str,
) -> None:
    db = Mock(spec=Session)
    update_last_login = Mock()
    monkeypatch.setattr(
        auth_service.user_repository,
        "get_by_identifier",
        lambda received_db, identifier: resolved_user,
    )
    monkeypatch.setattr(
        auth_service.user_repository,
        "update_last_login",
        update_last_login,
    )

    with pytest.raises(
        auth_service.InvalidCredentialsError,
        match=auth_service.INVALID_CREDENTIALS_MESSAGE,
    ):
        auth_service.authenticate_user(
            db,
            identifier="unknown",
            password=password,
        )

    update_last_login.assert_not_called()


def test_authenticate_user_rejects_inactive_user_without_updating_login(
    monkeypatch,
) -> None:
    user = make_user(
        hashed_password=get_password_hash("correct-password"),
        is_active=False,
    )
    db = Mock(spec=Session)
    update_last_login = Mock()
    monkeypatch.setattr(
        auth_service.user_repository,
        "get_by_identifier",
        lambda received_db, identifier: user,
    )
    monkeypatch.setattr(
        auth_service.user_repository,
        "update_last_login",
        update_last_login,
    )

    with pytest.raises(
        auth_service.InvalidCredentialsError,
        match=auth_service.INACTIVE_ACCOUNT_MESSAGE,
    ):
        auth_service.authenticate_user(
            db,
            identifier=user.username,
            password="correct-password",
        )

    update_last_login.assert_not_called()


def test_change_current_user_password_hashes_and_saves_new_password(monkeypatch) -> None:
    current_password = "CurrentPassword123!"
    new_password = "NewPassword123!"
    user = make_user(hashed_password=get_password_hash(current_password))
    db = Mock(spec=Session)
    saved_users: list[User] = []

    def save(received_db: Session, received_user: User) -> User:
        assert received_db is db
        saved_users.append(received_user)
        return received_user

    monkeypatch.setattr(auth_service.user_repository, "save", save)

    response = auth_service.change_current_user_password(
        db,
        current_user=user,
        payload=ChangePasswordRequest(
            current_password=current_password,
            new_password=new_password,
            confirm_password=new_password,
        ),
    )

    assert response.message == "Mot de passe mis à jour avec succès."
    assert saved_users == [user]
    assert user.hashed_password != new_password
    assert auth_service.verify_password(new_password, user.hashed_password)
    assert not auth_service.verify_password(current_password, user.hashed_password)


@pytest.mark.parametrize(
    ("payload", "expected_message"),
    [
        (
            ChangePasswordRequest(
                current_password="wrong-password",
                new_password="NewPassword123!",
                confirm_password="NewPassword123!",
            ),
            "Mot de passe actuel incorrect.",
        ),
        (
            ChangePasswordRequest(
                current_password="CurrentPassword123!",
                new_password="NewPassword123!",
                confirm_password="OtherPassword123!",
            ),
            "La confirmation du mot de passe ne correspond pas.",
        ),
        (
            ChangePasswordRequest(
                current_password="CurrentPassword123!",
                new_password="short",
                confirm_password="short",
            ),
            "Le nouveau mot de passe doit contenir au moins 8 caractères.",
        ),
        (
            ChangePasswordRequest(
                current_password="CurrentPassword123!",
                new_password="CurrentPassword123!",
                confirm_password="CurrentPassword123!",
            ),
            "Le nouveau mot de passe doit être différent du mot de passe actuel.",
        ),
    ],
)
def test_change_current_user_password_rejects_invalid_requests(
    monkeypatch,
    payload: ChangePasswordRequest,
    expected_message: str,
) -> None:
    user = make_user(hashed_password=get_password_hash("CurrentPassword123!"))
    save = Mock()
    monkeypatch.setattr(auth_service.user_repository, "save", save)

    with pytest.raises(auth_service.PasswordChangeError, match=expected_message):
        auth_service.change_current_user_password(
            Mock(spec=Session),
            current_user=user,
            payload=payload,
        )

    save.assert_not_called()


def test_change_current_user_password_rejects_user_without_password_hash(
    monkeypatch,
) -> None:
    user = make_user(hashed_password=None)
    save = Mock()
    monkeypatch.setattr(auth_service.user_repository, "save", save)

    with pytest.raises(
        auth_service.PasswordChangeError,
        match="Mot de passe actuel incorrect.",
    ):
        auth_service.change_current_user_password(
            Mock(spec=Session),
            current_user=user,
            payload=ChangePasswordRequest(
                current_password="CurrentPassword123!",
                new_password="NewPassword123!",
                confirm_password="NewPassword123!",
            ),
        )

    save.assert_not_called()


def test_build_auth_user_uses_partial_access_for_unknown_role() -> None:
    user = make_user(
        role="custom_role",
        display_name="Dr. Profile",
        avatar_path="/static/uploads/avatars/avatar.png",
    )

    result = auth_service.build_auth_user(user)

    assert result.role_label == "custom_role"
    assert result.access_level == "partial"
    assert result.display_name == "Dr. Profile"
    assert result.avatar_url == "/static/uploads/avatars/avatar.png"
    assert "hashed_password" not in result.model_dump()


def test_update_current_user_profile_saves_display_name(monkeypatch) -> None:
    user = make_user()
    db = Mock(spec=Session)
    saved_users: list[User] = []

    def save(received_db: Session, received_user: User) -> User:
        assert received_db is db
        saved_users.append(received_user)
        return received_user

    monkeypatch.setattr(auth_service.user_repository, "save", save)

    response = auth_service.update_current_user_profile(
        db,
        current_user=user,
        payload=AuthProfileUpdateRequest(display_name="  Dr. Profile  "),
    )

    assert response.display_name == "Dr. Profile"
    assert user.display_name == "Dr. Profile"
    assert saved_users == [user]


def test_update_current_user_avatar_stores_file_and_deletes_old_avatar(
    monkeypatch,
    tmp_path: Path,
) -> None:
    old_file = tmp_path / "old.png"
    old_file.write_bytes(PNG_BYTES)
    old_avatar_path = f"{auth_service.AVATAR_PUBLIC_PREFIX}/old.png"
    user = make_user(avatar_path=old_avatar_path)
    db = Mock(spec=Session)

    monkeypatch.setattr(auth_service, "AVATAR_UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(
        auth_service.user_repository,
        "save",
        lambda received_db, received_user: received_user,
    )

    response = auth_service.update_current_user_avatar(
        db,
        current_user=user,
        file_bytes=PNG_BYTES,
    )

    assert response.avatar_url is not None
    assert response.avatar_url.startswith("/static/uploads/avatars/avatar_2_")
    assert response.avatar_url.endswith(".png")
    assert not old_file.exists()

    new_file = tmp_path / response.avatar_url.rsplit("/", 1)[-1]
    assert new_file.read_bytes() == PNG_BYTES


def test_update_current_user_avatar_rejects_invalid_bytes() -> None:
    with pytest.raises(
        auth_service.AvatarUploadError,
        match="Format d’avatar invalide",
    ):
        auth_service.update_current_user_avatar(
            Mock(spec=Session),
            current_user=make_user(),
            file_bytes=b"not an image",
        )


def test_delete_current_user_avatar_clears_field_and_deletes_local_file(
    monkeypatch,
    tmp_path: Path,
) -> None:
    avatar_file = tmp_path / "avatar.png"
    avatar_file.write_bytes(PNG_BYTES)
    user = make_user(
        avatar_path=f"{auth_service.AVATAR_PUBLIC_PREFIX}/{avatar_file.name}"
    )
    monkeypatch.setattr(auth_service, "AVATAR_UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(
        auth_service.user_repository,
        "save",
        lambda received_db, received_user: received_user,
    )

    response = auth_service.delete_current_user_avatar(
        Mock(spec=Session),
        current_user=user,
    )

    assert response.avatar_url is None
    assert user.avatar_path is None
    assert not avatar_file.exists()


def test_resolve_current_user_uses_numeric_token_subject(monkeypatch) -> None:
    user = make_user()
    db = Mock(spec=Session)
    monkeypatch.setattr(
        auth_service,
        "verify_access_token",
        lambda token: {"sub": "2"},
    )
    monkeypatch.setattr(
        auth_service.user_repository,
        "get_by_id",
        lambda received_db, id_user: user if id_user == 2 else None,
    )

    assert auth_service.resolve_current_user(db, "valid-token") is user


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"sub": None},
        {"sub": "not-a-number"},
        {"sub": "0"},
    ],
)
def test_resolve_current_user_rejects_invalid_subject(monkeypatch, payload) -> None:
    monkeypatch.setattr(
        auth_service,
        "verify_access_token",
        lambda token: payload,
    )

    with pytest.raises(auth_service.InvalidTokenError):
        auth_service.resolve_current_user(Mock(spec=Session), "invalid-token")


def test_resolve_current_user_rejects_missing_user(monkeypatch) -> None:
    monkeypatch.setattr(
        auth_service,
        "verify_access_token",
        lambda token: {"sub": "999"},
    )
    monkeypatch.setattr(
        auth_service.user_repository,
        "get_by_id",
        lambda received_db, id_user: None,
    )

    with pytest.raises(auth_service.InvalidTokenError):
        auth_service.resolve_current_user(Mock(spec=Session), "orphan-token")


def test_resolve_current_user_rejects_inactive_user(monkeypatch) -> None:
    user = make_user(is_active=False)
    monkeypatch.setattr(
        auth_service,
        "verify_access_token",
        lambda token: {"sub": str(user.id_user)},
    )
    monkeypatch.setattr(
        auth_service.user_repository,
        "get_by_id",
        lambda received_db, id_user: user,
    )

    with pytest.raises(auth_service.InvalidTokenError):
        auth_service.resolve_current_user(Mock(spec=Session), "inactive-token")


def test_require_roles_accepts_allowed_role() -> None:
    user = make_user(role="admin")
    dependency = require_roles("admin")

    assert dependency(user) is user


def test_require_roles_rejects_disallowed_role() -> None:
    dependency = require_roles("admin")

    with pytest.raises(HTTPException) as exc_info:
        dependency(make_user(role="assistant"))

    assert exc_info.value.status_code == 403
