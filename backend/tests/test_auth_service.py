from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_roles
from app.core.security import get_password_hash
from app.models.user import User
from app.services import auth_service


def make_user(
    *,
    id_user: int = 2,
    username: str = "chef_pharmacie",
    email: str = "chef.service@pharmaflow.local",
    role: str = "chef_service",
    hashed_password: str | None = None,
) -> User:
    return User(
        id_user=id_user,
        username=username,
        email=email,
        role=role,
        hashed_password=hashed_password,
        derniere_connexion=None,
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
    assert response.user.role_label == "Chef de service"
    assert response.user.access_level == "complete"
    assert response.user.derniere_connexion == login_time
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


def test_build_auth_user_uses_partial_access_for_unknown_role() -> None:
    user = make_user(role="custom_role")

    result = auth_service.build_auth_user(user)

    assert result.role_label == "custom_role"
    assert result.access_level == "partial"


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


def test_require_roles_accepts_allowed_role() -> None:
    user = make_user(role="admin")
    dependency = require_roles("admin")

    assert dependency(user) is user


def test_require_roles_rejects_disallowed_role() -> None:
    dependency = require_roles("admin")

    with pytest.raises(HTTPException) as exc_info:
        dependency(make_user(role="assistant"))

    assert exc_info.value.status_code == 403
