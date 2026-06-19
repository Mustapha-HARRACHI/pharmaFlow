from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.main import app
from app.ml.forecasting import (
    ENSEMBLE_STRATEGY_BALANCED,
    MODEL_NAME_HW_ENSEMBLE,
    ForecastResult,
)
from app.models import Article, Base, Commercial, Consommation, Depot
from app.services import forecast_service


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
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture(autouse=True)
def deterministic_forecast(monkeypatch: pytest.MonkeyPatch) -> None:
    prediction = [7.0] * 52
    result = ForecastResult(
        model_name=MODEL_NAME_HW_ENSEMBLE,
        horizon=52,
        ensemble_strategy=ENSEMBLE_STRATEGY_BALANCED,
        y_pred=prediction,
        y_pred_hw_grid=prediction.copy(),
        y_pred_stl_holt=prediction.copy(),
        y_pred_naive=prediction.copy(),
        y_pred_snaive=prediction.copy(),
        snaive_period=13,
        hw_variant="pytest_hw",
        stl_variant="pytest_stl",
        hw_score_internal=None,
        stl_score_internal=None,
        hw_n_candidates=1,
        hw_n_success=1,
        stl_n_candidates=1,
        stl_n_success=1,
        warnings=[],
    )
    monkeypatch.setattr(
        forecast_service,
        "forecast_holt_winters_ensemble",
        lambda *_args, **_kwargs: result,
    )


def _create_evaluable_article(
    db: Session,
    *,
    article_id_suffix: int,
    nomenclature: str,
    dci: str,
    stock: int = 100,
    expiry_date: date | None = date(2026, 6, 30),
) -> Article:
    depot = db.get(Depot, 8_900_001)
    if depot is None:
        depot = Depot(code_depot=8_900_001, depot="PYTEST RISK API CENTRAL")
        db.add(depot)
        db.flush()

    article = Article(
        dci=dci,
        nomenclature=nomenclature,
        famille_code=900,
        chaine_froid=False,
        active=True,
    )
    db.add(article)
    db.flush()
    db.add(
        Commercial(
            idarticulo=8_900_000 + article_id_suffix,
            articulo=f"PYTEST RISK API COMMERCIAL {article_id_suffix}",
            stock=stock,
            prix=Decimal("1.0000"),
            lot=f"LOT-{article_id_suffix}",
            date_peremption=expiry_date,
            code_depot=depot.code_depot,
            id_article=article.id_article,
        )
    )
    db.add_all(
        [
            Consommation(
                famille_code=900,
                article=article.nomenclature,
                qte=Decimal("10.000"),
                date_consommation=date(2026, 1, 5) + timedelta(weeks=week),
            )
            for week in range(5)
        ]
    )
    db.commit()
    return article


def test_risks_route_is_registered_as_post() -> None:
    openapi = app.openapi()

    assert "/api/v1/risks/evaluate" in openapi["paths"]
    assert set(openapi["paths"]["/api/v1/risks/evaluate"]) == {"post"}


def test_risks_endpoint_generates_then_reuses_forecast_cache(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_evaluable_article(
        db_session,
        article_id_suffix=1,
        nomenclature="PYTEST RISK API ALPHA",
        dci="PYTEST RISK API ALPHA DCI",
    )

    first_response = client.post(
        "/api/v1/risks/evaluate?page=1&page_size=10"
        "&search=PYTEST%20RISK%20API%20ALPHA"
    )
    second_response = client.post(
        "/api/v1/risks/evaluate?page=1&page_size=10"
        "&search=PYTEST%20RISK%20API%20ALPHA"
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    first = first_response.json()
    second = second_response.json()
    assert first["reference_date"] == "2026-02-02"
    assert first["page"] == 1
    assert first["page_size"] == 10
    assert first["total"] == 1
    assert first["pages"] == 1
    assert first["forecasts_generated"] == 1
    assert first["cache_hits"] == 0
    assert second["forecasts_generated"] == 0
    assert second["cache_hits"] == 1
    assert first["items"][0]["article_id"] == article.id_article
    assert first["items"][0]["stock_total"] == "100.000"
    assert first["items"][0]["prevision_qte"] is not None
    assert first["items"][0]["commercial_lines"][0]["prevision_qte"] is not None
    assert len(first["items"][0]["commercial_lines"]) == 1


def test_risks_endpoint_search_and_page_size_cap(
    client: TestClient,
    db_session: Session,
) -> None:
    _create_evaluable_article(
        db_session,
        article_id_suffix=2,
        nomenclature="PYTEST RISK API SEARCHABLE",
        dci="PYTEST RISK API ONE",
    )
    _create_evaluable_article(
        db_session,
        article_id_suffix=3,
        nomenclature="PYTEST RISK API OTHER",
        dci="PYTEST RISK API SPECIAL DCI",
    )

    response = client.post(
        "/api/v1/risks/evaluate?page=1&page_size=99&search=SPECIAL%20DCI"
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["page_size"] == 20
    assert payload["total"] == 0
    assert payload["items"] == []


def test_risks_endpoint_accepts_backend_sorting_before_pagination(
    client: TestClient,
    db_session: Session,
) -> None:
    high_stock = _create_evaluable_article(
        db_session,
        article_id_suffix=4,
        nomenclature="PYTEST RISK API SORT HIGH",
        dci="PYTEST RISK API SORT HIGH DCI",
        stock=200,
    )
    _create_evaluable_article(
        db_session,
        article_id_suffix=5,
        nomenclature="PYTEST RISK API SORT LOW",
        dci="PYTEST RISK API SORT LOW DCI",
        stock=10,
    )

    response = client.post(
        "/api/v1/risks/evaluate?page=1&page_size=1"
        "&search=PYTEST%20RISK%20API%20SORT"
        "&sort_by=stock_total&sort_dir=desc"
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 2
    assert payload["items"][0]["article_id"] == high_stock.id_article


def test_risks_endpoint_rejects_unsupported_sort(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/risks/evaluate?sort_by=nomenclature&sort_dir=asc"
    )

    assert response.status_code == 422


def test_risks_endpoint_rejects_invalid_page(
    client: TestClient,
) -> None:
    response = client.post("/api/v1/risks/evaluate?page=0&page_size=10")

    assert response.status_code == 400
    assert "page" in response.json()["detail"].lower()
