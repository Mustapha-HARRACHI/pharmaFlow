from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.core.security import create_access_token, get_password_hash, verify_password
from app.main import app
from app.models import Base, User


@pytest.fixture()
def users_session_factory() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    with factory() as db:
        db.add_all(
            [
                User(
                    id_user=1,
                    username="admin_principal",
                    email="admin@pharmaflow.local",
                    role="admin",
                    hashed_password=get_password_hash("AdminPassword123!"),
                ),
                User(
                    id_user=2,
                    username="chef_pharmacie",
                    email="chef@pharmaflow.local",
                    role="chef_service",
                    hashed_password=get_password_hash("ChefPassword123!"),
                ),
                User(
                    id_user=3,
                    username="assistant_stock",
                    email="assistant@pharmaflow.local",
                    role="assistant",
                    hashed_password=get_password_hash("AssistantPassword123!"),
                ),
            ]
        )
        db.commit()

    try:
        yield factory
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def users_client(
    users_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        with users_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)


def headers_for(id_user: int) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(subject=str(id_user))}"}


def create_payload(
    *,
    username: str = "temporary_user",
    email: str = "temporary@pharmaflow.local",
    role: str = "assistant",
    password: str = "StrongPassword123!",
) -> dict[str, str]:
    return {
        "username": username,
        "email": email,
        "role": role,
        "password": password,
    }


def test_admin_can_list_users_with_safe_role_details(
    users_client: TestClient,
) -> None:
    response = users_client.get("/api/v1/users", headers=headers_for(1))

    assert response.status_code == 200
    payload = response.json()
    assert [user["role"] for user in payload] == [
        "admin",
        "chef_service",
        "assistant",
    ]
    assert payload[0]["role_label"] == "Administrateur SI"
    assert payload[1]["role_label"] == "Pharmacien hospitalier"
    assert payload[2]["role_label"] == "Préparateur"
    assert payload[1]["access_level"] == "complete"
    assert all(user["is_active"] for user in payload)
    assert all("hashed_password" not in user for user in payload)


@pytest.mark.parametrize(
    "role",
    [
        "preparateur",
        "pharmacien_hospitalier",
        "responsable_logistique",
        "assistant",
        "chef_service",
    ],
)
def test_admin_can_create_supported_users(
    users_client: TestClient,
    role: str,
) -> None:
    response = users_client.post(
        "/api/v1/users",
        headers=headers_for(1),
        json=create_payload(
            username=f"created_{role}",
            email=f"created-{role}@pharmaflow.local",
            role=role,
        ),
    )

    expected_role = {
        "assistant": "preparateur",
        "chef_service": "pharmacien_hospitalier",
    }.get(role, role)

    assert response.status_code == 201
    assert response.json()["role"] == expected_role
    assert response.json()["is_active"] is True
    assert "hashed_password" not in response.json()


def test_admin_can_update_email_role_and_password(
    users_client: TestClient,
    users_session_factory: sessionmaker[Session],
) -> None:
    password = "NewStrongPassword123!"
    response = users_client.patch(
        "/api/v1/users/3",
        headers=headers_for(1),
        json={
            "email": "assistant.updated@pharmaflow.local",
            "role": "chef_service",
            "password": password,
        },
    )

    assert response.status_code == 200
    assert response.json()["email"] == "assistant.updated@pharmaflow.local"
    assert response.json()["role"] == "pharmacien_hospitalier"
    assert "hashed_password" not in response.json()
    with users_session_factory() as db:
        stored = db.get(User, 3)
        assert stored is not None
        assert stored.hashed_password != password
        assert verify_password(password, stored.hashed_password)


def test_delete_deactivates_allowed_user_without_physical_delete(
    users_client: TestClient,
    users_session_factory: sessionmaker[Session],
) -> None:
    response = users_client.delete("/api/v1/users/3", headers=headers_for(1))

    assert response.status_code == 204
    assert response.content == b""
    assert users_client.get(
        "/api/v1/auth/me",
        headers=headers_for(3),
    ).status_code == 401
    with users_session_factory() as db:
        stored = db.get(User, 3)
        assert stored is not None
        assert stored.is_active is False


def test_admin_cannot_deactivate_self_or_demote_last_admin(
    users_client: TestClient,
) -> None:
    delete_response = users_client.delete(
        "/api/v1/users/1",
        headers=headers_for(1),
    )
    demote_response = users_client.patch(
        "/api/v1/users/1",
        headers=headers_for(1),
        json={"role": "assistant"},
    )

    assert delete_response.status_code == 403
    assert delete_response.json()["detail"] == "L’Administrateur SI principal ne peut pas être désactivé."
    assert demote_response.status_code == 403


def test_pharmacien_cannot_act_on_admin_si(
    users_client: TestClient,
) -> None:
    patch_response = users_client.patch(
        "/api/v1/users/1",
        headers=headers_for(2),
        json={"email": "blocked@pharmaflow.local"},
    )
    delete_response = users_client.delete("/api/v1/users/1", headers=headers_for(2))
    create_admin_response = users_client.post(
        "/api/v1/users",
        headers=headers_for(2),
        json=create_payload(
            username="blocked_admin",
            email="blocked-admin@pharmaflow.local",
            role="admin_si",
        ),
    )

    assert patch_response.status_code == 403
    assert delete_response.status_code == 403
    assert create_admin_response.status_code == 403


@pytest.mark.parametrize("role", ["admin_si", "admin", "Administrateur système"])
def test_admin_creation_is_forbidden_for_all_managers(
    users_client: TestClient,
    role: str,
) -> None:
    response = users_client.post(
        "/api/v1/users",
        headers=headers_for(1),
        json=create_payload(
            username=f"blocked_{role}",
            email=f"blocked-{role}@pharmaflow.local",
            role=role,
        ),
    )

    assert response.status_code == 403
    assert "Administrateur SI" in response.json()["detail"]


def test_admin_can_deactivate_non_admin_user(
    users_client: TestClient,
    users_session_factory: sessionmaker[Session],
) -> None:
    with users_session_factory() as db:
        target = db.get(User, 2)
        assert target is not None
        target.role = "responsable_logistique"
        db.commit()

    response = users_client.delete("/api/v1/users/2", headers=headers_for(1))
    assert response.status_code == 204
    with users_session_factory() as db:
        target = db.get(User, 2)
        assert target is not None
        assert target.is_active is False


@pytest.mark.parametrize("id_user", [3])
@pytest.mark.parametrize(
    ("method", "path", "json"),
    [
        ("get", "/api/v1/users", None),
        ("post", "/api/v1/users", create_payload()),
        ("patch", "/api/v1/users/1", {"email": "blocked@pharmaflow.local"}),
        ("delete", "/api/v1/users/1", None),
    ],
)
def test_non_admin_roles_cannot_manage_users(
    users_client: TestClient,
    id_user: int,
    method: str,
    path: str,
    json: dict[str, str] | None,
) -> None:
    response = users_client.request(
        method,
        path,
        headers=headers_for(id_user),
        json=json,
    )

    assert response.status_code == 403


def test_pharmacien_can_manage_non_admin_users(
    users_client: TestClient,
    users_session_factory: sessionmaker[Session],
) -> None:
    create_response = users_client.post(
        "/api/v1/users",
        headers=headers_for(2),
        json=create_payload(
            username="prep_by_pharmacien",
            email="prep-by-pharmacien@pharmaflow.local",
            role="preparateur",
        ),
    )
    assert create_response.status_code == 201

    created_id = create_response.json()["id_user"]
    patch_response = users_client.patch(
        f"/api/v1/users/{created_id}",
        headers=headers_for(2),
        json={"role": "responsable_logistique"},
    )
    delete_response = users_client.delete(
        f"/api/v1/users/{created_id}",
        headers=headers_for(2),
    )

    assert patch_response.status_code == 200
    assert patch_response.json()["role"] == "responsable_logistique"
    assert delete_response.status_code == 204
    with users_session_factory() as db:
        stored = db.get(User, created_id)
        assert stored is not None
        assert stored.is_active is False


def test_responsable_logistique_cannot_manage_users(
    users_client: TestClient,
    users_session_factory: sessionmaker[Session],
) -> None:
    with users_session_factory() as db:
        user = db.get(User, 3)
        assert user is not None
        user.role = "responsable_logistique"
        db.commit()

    response = users_client.get("/api/v1/users", headers=headers_for(3))

    assert response.status_code == 403


def test_duplicate_username_and_email_return_conflict(
    users_client: TestClient,
) -> None:
    duplicate_username = users_client.post(
        "/api/v1/users",
        headers=headers_for(1),
        json=create_payload(
            username="assistant_stock",
            email="unique@pharmaflow.local",
        ),
    )
    duplicate_email = users_client.post(
        "/api/v1/users",
        headers=headers_for(1),
        json=create_payload(
            username="unique_user",
            email="assistant@pharmaflow.local",
        ),
    )

    assert duplicate_username.status_code == 409
    assert duplicate_email.status_code == 409


def test_invalid_role_and_input_return_validation_error(
    users_client: TestClient,
) -> None:
    invalid_role = users_client.post(
        "/api/v1/users",
        headers=headers_for(1),
        json=create_payload(role="owner"),
    )
    short_password = users_client.post(
        "/api/v1/users",
        headers=headers_for(1),
        json=create_payload(password="short"),
    )

    assert invalid_role.status_code == 422
    assert short_password.status_code == 422


def test_missing_and_invalid_tokens_return_unauthorized(
    users_client: TestClient,
) -> None:
    missing = users_client.get("/api/v1/users")
    invalid = users_client.get(
        "/api/v1/users",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert missing.status_code == 401
    assert invalid.status_code == 401


def test_missing_user_returns_not_found(users_client: TestClient) -> None:
    update_response = users_client.patch(
        "/api/v1/users/999",
        headers=headers_for(1),
        json={"email": "missing@pharmaflow.local"},
    )
    delete_response = users_client.delete(
        "/api/v1/users/999",
        headers=headers_for(1),
    )

    assert update_response.status_code == 404
    assert delete_response.status_code == 404
