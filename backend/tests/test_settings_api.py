from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models import ApplicationSetting, Base, User


DEFAULT_CONFIGURATION = {
    "forecastable_family_code": 900,
    "forecastable_family_label": "Médicaments",
    "expiry_critical_percentage": 70,
    "near_expiry_horizon_days": 30,
    "default_forecast_horizon_weeks": 12,
    "dashboard_priority_limit": 5,
    "notification_priority_limit": 15,
}


@pytest.fixture()
def settings_session_factory() -> Generator[sessionmaker[Session], None, None]:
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
def settings_client(
    settings_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        with settings_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)


def headers_for(id_user: int) -> dict[str, str]:
    token = create_access_token(subject=str(id_user))
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("id_user", [1, 2, 3])
def test_authenticated_users_can_read_seeded_configuration(
    settings_client: TestClient,
    settings_session_factory: sessionmaker[Session],
    id_user: int,
) -> None:
    response = settings_client.get(
        "/api/v1/settings/configuration",
        headers=headers_for(id_user),
    )

    assert response.status_code == 200
    payload = response.json()
    for key, value in DEFAULT_CONFIGURATION.items():
        assert payload[key] == value
    assert payload["updated_at"] is not None
    assert payload["updated_by"] is None
    assert "secret" not in response.text.lower()
    assert "password" not in response.text.lower()
    assert "token" not in response.text.lower()

    with settings_session_factory() as db:
        assert db.query(ApplicationSetting).count() == len(DEFAULT_CONFIGURATION)


def test_missing_and_invalid_tokens_are_rejected(
    settings_client: TestClient,
) -> None:
    missing = settings_client.get("/api/v1/settings/configuration")
    invalid = settings_client.get(
        "/api/v1/settings/configuration",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert missing.status_code == 401
    assert invalid.status_code == 401


def test_admin_can_update_configuration_and_audit_metadata(
    settings_client: TestClient,
) -> None:
    response = settings_client.patch(
        "/api/v1/settings/configuration",
        headers=headers_for(1),
        json={
            "expiry_critical_percentage": 75,
            "near_expiry_horizon_days": 45,
            "dashboard_priority_limit": 10,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["expiry_critical_percentage"] == 75
    assert payload["near_expiry_horizon_days"] == 45
    assert payload["dashboard_priority_limit"] == 10
    assert payload["forecastable_family_code"] == 900
    assert payload["updated_at"] is not None
    assert payload["updated_by"] == {
        "id_user": 1,
        "username": "admin_principal",
    }

    persisted = settings_client.get(
        "/api/v1/settings/configuration",
        headers=headers_for(2),
    )
    assert persisted.status_code == 200
    assert persisted.json()["near_expiry_horizon_days"] == 45
    assert persisted.json()["updated_by"]["username"] == "admin_principal"


@pytest.mark.parametrize("id_user", [2, 3])
def test_non_admin_users_cannot_update_configuration(
    settings_client: TestClient,
    id_user: int,
) -> None:
    response = settings_client.patch(
        "/api/v1/settings/configuration",
        headers=headers_for(id_user),
        json={"near_expiry_horizon_days": 45},
    )

    assert response.status_code == 403


@pytest.mark.parametrize(
    "payload",
    [
        {"forecastable_family_code": 0},
        {"forecastable_family_label": ""},
        {"forecastable_family_label": "x" * 121},
        {"expiry_critical_percentage": 0},
        {"expiry_critical_percentage": 101},
        {"near_expiry_horizon_days": 0},
        {"near_expiry_horizon_days": 366},
        {"default_forecast_horizon_weeks": 0},
        {"default_forecast_horizon_weeks": 53},
        {"dashboard_priority_limit": 0},
        {"dashboard_priority_limit": 51},
        {"notification_priority_limit": 0},
        {"notification_priority_limit": 51},
        {"near_expiry_horizon_days": True},
        {"near_expiry_horizon_days": None},
    ],
)
def test_invalid_configuration_values_return_validation_error(
    settings_client: TestClient,
    payload: dict[str, object],
) -> None:
    response = settings_client.patch(
        "/api/v1/settings/configuration",
        headers=headers_for(1),
        json=payload,
    )

    assert response.status_code == 422
