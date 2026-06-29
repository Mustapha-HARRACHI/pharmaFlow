from __future__ import annotations

from collections.abc import Generator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models import Base, User


TEST_PASSWORD = "route-protection-password"


@pytest.fixture()
def protected_session_factory() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    with session_factory() as db:
        db.add(
            User(
                id_user=1,
                username="route_protection_admin",
                email="route-protection@pharmaflow.local",
                role="admin",
                hashed_password=get_password_hash(TEST_PASSWORD),
            )
        )
        db.commit()

    try:
        yield session_factory
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def protected_client(
    protected_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        with protected_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture()
def valid_auth_headers() -> dict[str, str]:
    token = create_access_token(subject="1")
    return {"Authorization": f"Bearer {token}"}


def test_health_and_login_remain_public(protected_client: TestClient) -> None:
    health_response = protected_client.get("/api/v1/health")
    login_response = protected_client.post(
        "/api/v1/auth/login",
        json={
            "identifier": "route_protection_admin",
            "password": TEST_PASSWORD,
        },
    )

    assert health_response.status_code == 200
    assert login_response.status_code == 200


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/dashboard/overview"),
        ("GET", "/api/v1/dashboard/details/shortage_high"),
        ("POST", "/api/v1/dashboard/coverage/generate-next"),
        ("GET", "/api/v1/data-availability"),
        ("GET", "/api/v1/articles"),
        ("GET", "/api/v1/articles/1/view"),
        ("POST", "/api/v1/risks/evaluate"),
        ("POST", "/api/v1/imports/articles/validate"),
    ],
)
def test_business_routes_reject_missing_token(
    protected_client: TestClient,
    method: str,
    path: str,
) -> None:
    response = protected_client.request(method, path)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/dashboard/overview"),
        ("GET", "/api/v1/dashboard/details/shortage_high"),
        ("POST", "/api/v1/dashboard/coverage/generate-next"),
        ("GET", "/api/v1/data-availability"),
        ("GET", "/api/v1/articles"),
        ("POST", "/api/v1/risks/evaluate"),
    ],
)
def test_business_routes_accept_valid_token(
    protected_client: TestClient,
    valid_auth_headers: dict[str, str],
    method: str,
    path: str,
) -> None:
    response = protected_client.request(
        method,
        path,
        headers=valid_auth_headers,
    )

    assert response.status_code == 200


def test_import_validation_accepts_valid_token(
    protected_client: TestClient,
    valid_auth_headers: dict[str, str],
) -> None:
    response = protected_client.post(
        "/api/v1/imports/articles/validate",
        headers=valid_auth_headers,
        files={
            "file": (
                "invalid.xlsx",
                b"not a workbook",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    assert response.status_code == 200


@pytest.mark.parametrize(
    "headers",
    [
        {"Authorization": "Bearer invalid-token"},
        {
            "Authorization": (
                "Bearer "
                + create_access_token(
                    subject="1",
                    expires_delta=timedelta(seconds=-1),
                )
            )
        },
    ],
)
def test_business_route_rejects_invalid_or_expired_token(
    protected_client: TestClient,
    headers: dict[str, str],
) -> None:
    response = protected_client.get(
        "/api/v1/dashboard/overview",
        headers=headers,
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_cors_preflight_does_not_require_authentication(
    protected_client: TestClient,
) -> None:
    response = protected_client.options(
        "/api/v1/dashboard/overview",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
