from __future__ import annotations

from collections.abc import Generator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.main import app
from app.models import Base, Consommation


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def client(
    db_session: Session,
    auth_headers: dict[str, str],
) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app, headers=auth_headers) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_dashboard_route_is_registered_as_get() -> None:
    openapi = app.openapi()

    assert "/api/v1/dashboard/overview" in openapi["paths"]
    assert set(openapi["paths"]["/api/v1/dashboard/overview"]) == {"get"}


def test_dashboard_overview_empty_database_returns_safe_response(
    client: TestClient,
) -> None:
    response = client.get("/api/v1/dashboard/overview")

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {
        "reference_date",
        "generated_at",
        "status",
        "inventory",
        "consumption",
        "forecasting",
        "risks",
        "expiry_horizons",
        "charts",
        "priority_items",
    }
    assert payload["reference_date"] is None
    assert payload["status"] == {
        "risk_coverage": "none",
        "forecast_generation_triggered": False,
    }
    assert payload["inventory"] == {
        "total_articles": 0,
        "family_900_articles": 0,
        "commercial_lines": 0,
        "unlinked_commercial_lines": 0,
        "stock_total": "0",
        "stock_value_total": "0",
    }
    assert payload["consumption"] == {
        "total_quantity": "0",
        "last_12_months_quantity": "0",
    }
    assert payload["forecasting"]["forecastable_articles"] == 0
    assert payload["forecasting"]["cached_articles"] == 0
    assert payload["risks"]["evaluated_articles"] == 0
    assert payload["risks"]["unevaluated_articles"] == 0
    assert payload["charts"] == {
        "monthly_consumption": [],
        "top_stock_value": [],
        "stock_by_depot": [],
    }
    assert payload["priority_items"] == {
        "shortage": [],
        "expiry": [],
    }


def test_dashboard_monthly_consumption_matches_last_12_month_total(
    client: TestClient,
    db_session: Session,
) -> None:
    db_session.add_all(
        [
            Consommation(
                famille_code=900,
                article="DASHBOARD MONTHLY",
                qte=Decimal("4"),
                date_consommation=date(2025, 5, 1),
            ),
            Consommation(
                famille_code=900,
                article="DASHBOARD MONTHLY",
                qte=Decimal("6"),
                date_consommation=date(2026, 4, 29),
            ),
        ]
    )
    db_session.commit()

    response = client.get("/api/v1/dashboard/overview")

    assert response.status_code == 200
    payload = response.json()
    monthly = payload["charts"]["monthly_consumption"]
    assert len(monthly) == 12
    assert monthly[0]["month"] == "2025-05"
    assert monthly[-1]["month"] == "2026-04"
    assert sum(
        (Decimal(point["quantity"]) for point in monthly),
        Decimal("0"),
    ) == Decimal(payload["consumption"]["last_12_months_quantity"])
