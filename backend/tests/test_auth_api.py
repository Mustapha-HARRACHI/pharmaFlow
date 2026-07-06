from __future__ import annotations

from collections.abc import Generator
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models.user import User
from app.services import auth_service


TEST_PASSWORD = "Chef@2026#Service"
PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR"
    b"\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde"
)


@pytest.fixture()
def auth_session_factory() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    User.__table__.create(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    with session_factory() as db:
        db.add_all(
            [
                User(
                    id_user=2,
                    username="chef_pharmacie",
                    email="chef.service@pharmaflow.local",
                    role="chef_service",
                    hashed_password=get_password_hash(TEST_PASSWORD),
                ),
                User(
                    id_user=3,
                    username="assistant_stock",
                    email="assistant@pharmaflow.local",
                    role="assistant",
                    hashed_password=None,
                ),
                User(
                    id_user=4,
                    username="ancien_agent",
                    email="ancien.agent@pharmaflow.local",
                    role="preparateur",
                    hashed_password=get_password_hash("Inactive@2026#Agent"),
                    is_active=False,
                ),
            ]
        )
        db.commit()

    try:
        yield session_factory
    finally:
        engine.dispose()


@pytest.fixture()
def auth_client(
    auth_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        with auth_session_factory() as db:
            yield db

    monkeypatch.setattr(auth_service, "AVATAR_UPLOAD_DIR", tmp_path / "avatars")
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)


def login(auth_client: TestClient, identifier: str = "chef_pharmacie"):
    return auth_client.post(
        "/api/v1/auth/login",
        json={
            "identifier": identifier,
            "password": TEST_PASSWORD,
        },
    )


@pytest.mark.parametrize(
    "identifier",
    ["chef_pharmacie", "chef.service@pharmaflow.local"],
)
def test_login_accepts_username_or_email_and_updates_last_login(
    auth_client: TestClient,
    auth_session_factory: sessionmaker[Session],
    identifier: str,
) -> None:
    response = login(auth_client, identifier)

    assert response.status_code == 200
    payload = response.json()
    assert payload["token_type"] == "bearer"
    assert payload["access_token"]
    assert payload["user"] == {
        "id_user": 2,
        "username": "chef_pharmacie",
        "email": "chef.service@pharmaflow.local",
        "role": "chef_service",
        "role_label": "Pharmacien hospitalier",
        "access_level": "complete",
        "is_active": True,
        "derniere_connexion": payload["user"]["derniere_connexion"],
        "display_name": None,
        "avatar_url": None,
    }
    assert payload["user"]["derniere_connexion"] is not None
    assert "hashed_password" not in payload["user"]

    with auth_session_factory() as db:
        user = db.scalar(select(User).where(User.id_user == 2))
        assert user is not None
        assert user.derniere_connexion is not None


@pytest.mark.parametrize(
    ("identifier", "password"),
    [
        ("missing_user", TEST_PASSWORD),
        ("chef_pharmacie", "wrong-password"),
        ("assistant_stock", "Assistant@2026#Stock"),
        ("ancien_agent", "Inactive@2026#Agent"),
    ],
)
def test_login_rejects_invalid_credentials_with_generic_message(
    auth_client: TestClient,
    auth_session_factory: sessionmaker[Session],
    identifier: str,
    password: str,
) -> None:
    response = auth_client.post(
        "/api/v1/auth/login",
        json={"identifier": identifier, "password": password},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Identifiants incorrects"}

    with auth_session_factory() as db:
        users = list(db.scalars(select(User)))
        assert all(user.derniere_connexion is None for user in users)


def test_me_returns_safe_current_user(auth_client: TestClient) -> None:
    login_response = login(auth_client)
    token = login_response.json()["access_token"]

    response = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["username"] == "chef_pharmacie"
    assert response.json()["role_label"] == "Pharmacien hospitalier"
    assert response.json()["is_active"] is True
    assert response.json()["display_name"] is None
    assert response.json()["avatar_url"] is None
    assert "hashed_password" not in response.json()


def test_me_rejects_missing_invalid_expired_and_orphan_tokens(
    auth_client: TestClient,
) -> None:
    expired_token = create_access_token(
        subject="2",
        expires_delta=timedelta(seconds=-1),
    )
    orphan_token = create_access_token(subject="999")

    responses = [
        auth_client.get("/api/v1/auth/me"),
        auth_client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid-token"},
        ),
        auth_client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {expired_token}"},
        ),
        auth_client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {orphan_token}"},
        ),
    ]

    assert [response.status_code for response in responses] == [401, 401, 401, 401]


def test_me_rejects_inactive_current_user(auth_client: TestClient) -> None:
    inactive_token = create_access_token(subject="4")

    response = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {inactive_token}"},
    )

    assert response.status_code == 401


def test_logout_is_stateless_and_requires_a_valid_user(
    auth_client: TestClient,
) -> None:
    token = login(auth_client).json()["access_token"]

    response = auth_client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {token}"},
    )
    unauthorized_response = auth_client.post("/api/v1/auth/logout")

    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert unauthorized_response.status_code == 401


def test_authenticated_user_can_change_password_without_exposing_hash(
    auth_client: TestClient,
) -> None:
    token = login(auth_client).json()["access_token"]
    response = auth_client.patch(
        "/api/v1/auth/password",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "current_password": TEST_PASSWORD,
            "new_password": "NewPassword123!",
            "confirm_password": "NewPassword123!",
        },
    )

    assert response.status_code == 200
    assert response.json() == {"message": "Mot de passe mis à jour avec succès."}
    assert "hashed_password" not in response.text

    old_login_response = auth_client.post(
        "/api/v1/auth/login",
        json={"identifier": "chef_pharmacie", "password": TEST_PASSWORD},
    )
    new_login_response = auth_client.post(
        "/api/v1/auth/login",
        json={"identifier": "chef_pharmacie", "password": "NewPassword123!"},
    )

    assert old_login_response.status_code == 401
    assert new_login_response.status_code == 200
    assert "hashed_password" not in new_login_response.text


def test_change_password_rejects_missing_and_invalid_tokens(
    auth_client: TestClient,
) -> None:
    payload = {
        "current_password": TEST_PASSWORD,
        "new_password": "NewPassword123!",
        "confirm_password": "NewPassword123!",
    }

    missing_token_response = auth_client.patch(
        "/api/v1/auth/password",
        json=payload,
    )
    invalid_token_response = auth_client.patch(
        "/api/v1/auth/password",
        headers={"Authorization": "Bearer invalid-token"},
        json=payload,
    )

    assert missing_token_response.status_code == 401
    assert invalid_token_response.status_code == 401


@pytest.mark.parametrize(
    ("payload", "expected_detail"),
    [
        (
            {
                "current_password": "wrong-password",
                "new_password": "NewPassword123!",
                "confirm_password": "NewPassword123!",
            },
            "Mot de passe actuel incorrect.",
        ),
        (
            {
                "current_password": TEST_PASSWORD,
                "new_password": "NewPassword123!",
                "confirm_password": "OtherPassword123!",
            },
            "La confirmation du mot de passe ne correspond pas.",
        ),
        (
            {
                "current_password": TEST_PASSWORD,
                "new_password": "short",
                "confirm_password": "short",
            },
            "Le nouveau mot de passe doit contenir au moins 8 caractères.",
        ),
        (
            {
                "current_password": TEST_PASSWORD,
                "new_password": TEST_PASSWORD,
                "confirm_password": TEST_PASSWORD,
            },
            "Le nouveau mot de passe doit être différent du mot de passe actuel.",
        ),
    ],
)
def test_change_password_rejects_invalid_payloads(
    auth_client: TestClient,
    payload: dict[str, str],
    expected_detail: str,
) -> None:
    token = login(auth_client).json()["access_token"]

    response = auth_client.patch(
        "/api/v1/auth/password",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )

    assert response.status_code == 400
    assert response.json() == {"detail": expected_detail}
    assert "hashed_password" not in response.text


def test_update_profile_display_name_succeeds(
    auth_client: TestClient,
    auth_session_factory: sessionmaker[Session],
) -> None:
    token = login(auth_client).json()["access_token"]

    response = auth_client.patch(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"display_name": "Dr. Youssef Hafidi"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["display_name"] == "Dr. Youssef Hafidi"
    assert payload["username"] == "chef_pharmacie"
    assert payload["email"] == "chef.service@pharmaflow.local"
    assert payload["role"] == "chef_service"
    assert "hashed_password" not in payload

    with auth_session_factory() as db:
        user = db.get(User, 2)
        assert user is not None
        assert user.display_name == "Dr. Youssef Hafidi"


def test_update_profile_requires_auth(auth_client: TestClient) -> None:
    response = auth_client.patch(
        "/api/v1/auth/profile",
        json={"display_name": "Dr. Youssef Hafidi"},
    )

    assert response.status_code == 401


def test_avatar_upload_rejects_missing_auth(auth_client: TestClient) -> None:
    response = auth_client.post(
        "/api/v1/auth/avatar",
        files={"avatar": ("avatar.png", PNG_BYTES, "image/png")},
    )

    assert response.status_code == 401


def test_avatar_upload_accepts_valid_image(
    auth_client: TestClient,
    auth_session_factory: sessionmaker[Session],
) -> None:
    token = login(auth_client).json()["access_token"]

    response = auth_client.post(
        "/api/v1/auth/avatar",
        headers={"Authorization": f"Bearer {token}"},
        files={"avatar": ("avatar.png", PNG_BYTES, "image/png")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["avatar_url"].startswith("/static/uploads/avatars/avatar_2_")
    assert payload["avatar_url"].endswith(".png")
    assert "hashed_password" not in payload

    with auth_session_factory() as db:
        user = db.get(User, 2)
        assert user is not None
        assert user.avatar_path == payload["avatar_url"]


def test_avatar_upload_rejects_invalid_file_type(auth_client: TestClient) -> None:
    token = login(auth_client).json()["access_token"]

    response = auth_client.post(
        "/api/v1/auth/avatar",
        headers={"Authorization": f"Bearer {token}"},
        files={"avatar": ("avatar.txt", b"not an image", "text/plain")},
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "Format d’avatar invalide. Utilisez PNG, JPG ou WEBP."
    }


def test_avatar_upload_rejects_oversized_file(auth_client: TestClient) -> None:
    token = login(auth_client).json()["access_token"]
    oversized_image = b"\x89PNG\r\n\x1a\n" + (b"0" * auth_service.AVATAR_MAX_BYTES)

    response = auth_client.post(
        "/api/v1/auth/avatar",
        headers={"Authorization": f"Bearer {token}"},
        files={"avatar": ("avatar.png", oversized_image, "image/png")},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "L’avatar ne doit pas dépasser 2 Mo."}


def test_delete_avatar_clears_avatar_field(
    auth_client: TestClient,
    auth_session_factory: sessionmaker[Session],
) -> None:
    token = login(auth_client).json()["access_token"]
    upload_response = auth_client.post(
        "/api/v1/auth/avatar",
        headers={"Authorization": f"Bearer {token}"},
        files={"avatar": ("avatar.png", PNG_BYTES, "image/png")},
    )
    avatar_url = upload_response.json()["avatar_url"]

    response = auth_client.delete(
        "/api/v1/auth/avatar",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["avatar_url"] is None
    assert "hashed_password" not in response.text

    with auth_session_factory() as db:
        user = db.get(User, 2)
        assert user is not None
        assert user.avatar_path is None

    file_name = avatar_url.removeprefix(f"{auth_service.AVATAR_PUBLIC_PREFIX}/")
    assert not (auth_service.AVATAR_UPLOAD_DIR / file_name).exists()
