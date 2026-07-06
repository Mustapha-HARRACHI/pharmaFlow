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
from app.models import Article, Base, Commercial, Consommation, Depot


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
        "covered",
        "consumption",
        "forecasting",
        "risks",
        "expiry_horizons",
        "charts",
        "priority_items",
        "detail_lists",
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
    assert payload["covered"] == {
        "total_articles": 0,
        "commercial_lines": 0,
        "stock_quantity": "0",
        "stock_value": "0",
        "consumption_quantity": "0",
        "consumption_value": "0",
    }
    assert payload["consumption"] == {
        "total_quantity": "0",
        "last_12_months_quantity": "0",
        "historical_value": "0",
    }
    assert payload["forecasting"]["forecastable_articles"] == 0
    assert payload["forecasting"]["cached_articles"] == 0
    assert payload["risks"]["evaluated_articles"] == 0
    assert payload["risks"]["unevaluated_articles"] == 0
    assert payload["charts"] == {
        "monthly_consumption": [],
        "families_distribution": [],
        "depots_distribution": [],
        "top_stock_value": [],
        "top_consumption_value": [],
        "stock_by_depot": [],
    }
    assert payload["priority_items"] == {
        "shortage": [],
        "expiry": [],
    }
    assert payload["detail_lists"] == {
        "shortage_high": [],
        "expiry_high": [],
        "expired_or_due": [],
        "less_30_days": [],
    }


def test_dashboard_monthly_consumption_uses_all_normalized_data(
    client: TestClient,
    db_session: Session,
) -> None:
    depot = Depot(code_depot=701, depot="MONTHLY DASHBOARD DEPOT")
    article = Article(
        dci="MONTHLY DCI",
        nomenclature="DASHBOARD MONTHLY",
        famille_code=900,
        chaine_froid=False,
        active=True,
    )
    db_session.add_all([depot, article])
    db_session.flush()
    db_session.add_all(
        [
            Commercial(
                idarticulo=701_001,
                articulo="DASHBOARD MONTHLY COMMERCIAL",
                stock=5,
                prix=Decimal("2.0000"),
                lot="MONTHLY-LOT",
                date_peremption=date(2026, 12, 31),
                code_depot=depot.code_depot,
                id_article=article.id_article,
            ),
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
    ) == Decimal("10")
    assert sum(
        (Decimal(point["value"]) for point in monthly),
        Decimal("0"),
    ) == Decimal("20.0000")
    assert Decimal(payload["consumption"]["last_12_months_quantity"]) == Decimal("10")
    assert Decimal(payload["consumption"]["historical_value"]) == Decimal("20.0000000000")
    assert payload["covered"]["consumption_quantity"] == "0"
