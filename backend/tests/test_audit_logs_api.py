from __future__ import annotations

from collections.abc import Generator
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models import AuditLog, Base, User


@pytest.fixture()
def audit_session_factory() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    with factory() as db:
        db.add_all([
            User(
                id_user=1,
                username="admin_principal",
                email="admin@pharmaflow.local",
                role="admin",
                hashed_password=get_password_hash("AdminPassword123!"),
            ),
            User(
                id_user=2,
                username="pharmacien",
                email="pharmacien@pharmaflow.local",
                role="pharmacien_hospitalier",
                hashed_password=get_password_hash("Password123!"),
            ),
            User(
                id_user=3,
                username="preparateur",
                email="preparateur@pharmaflow.local",
                role="preparateur",
                hashed_password=get_password_hash("Password123!"),
            ),
            User(
                id_user=4,
                username="logistique",
                email="logistique@pharmaflow.local",
                role="responsable_logistique",
                hashed_password=get_password_hash("Password123!"),
            ),
        ])
        db.add_all([
            AuditLog(
                id_user=2,
                action="OLDER_ACTION",
                date_action=datetime(2026, 7, 1, 8, 0, tzinfo=timezone.utc),
            ),
            AuditLog(
                id_user=None,
                action="SYSTEM_ACTION",
                date_action=datetime(2026, 7, 1, 9, 0, tzinfo=timezone.utc),
            ),
            AuditLog(
                id_user=999,
                action="UNKNOWN_USER_ACTION",
                date_action=datetime(2026, 7, 1, 10, 0, tzinfo=timezone.utc),
            ),
            AuditLog(
                id_user=1,
                action="LATEST_ACTION",
                date_action=datetime(2026, 7, 1, 11, 0, tzinfo=timezone.utc),
            ),
        ])
        db.commit()

    try:
        yield factory
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def audit_client(
    audit_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        with audit_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)


def headers_for(id_user: int) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(subject=str(id_user))}"}


def test_admin_si_can_list_audit_logs(audit_client: TestClient) -> None:
    response = audit_client.get(
        "/api/v1/audit-logs",
        headers=headers_for(1),
        params={"limit": 3, "offset": 0},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 4
    assert payload["limit"] == 3
    assert payload["offset"] == 0
    assert [item["action"] for item in payload["items"]] == [
        "LATEST_ACTION",
        "UNKNOWN_USER_ACTION",
        "SYSTEM_ACTION",
    ]

    first = payload["items"][0]
    assert set(first) == {
        "id_audit",
        "id_user",
        "user",
        "actor_label",
        "action",
        "date_action",
    }
    assert first["id_user"] == 1
    assert first["user"]["username"] == "admin_principal"
    assert first["user"]["email"] == "admin@pharmaflow.local"
    assert first["actor_label"] == "admin_principal"


def test_audit_logs_include_system_and_unknown_actor_labels(
    audit_client: TestClient,
) -> None:
    response = audit_client.get(
        "/api/v1/audit-logs",
        headers=headers_for(1),
        params={"limit": 4},
    )

    assert response.status_code == 200
    items = response.json()["items"]
    unknown = next(item for item in items if item["action"] == "UNKNOWN_USER_ACTION")
    system = next(item for item in items if item["action"] == "SYSTEM_ACTION")
    assert unknown["user"] is None
    assert unknown["actor_label"] == "Utilisateur supprimé/inconnu"
    assert system["user"] is None
    assert system["actor_label"] == "Système"


@pytest.mark.parametrize("id_user", [2, 3, 4])
def test_non_admin_si_roles_cannot_list_audit_logs(
    audit_client: TestClient,
    id_user: int,
) -> None:
    response = audit_client.get("/api/v1/audit-logs", headers=headers_for(id_user))

    assert response.status_code == 403
