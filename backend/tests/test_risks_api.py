from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.main import app
from app.ml.forecasting import (
    ENSEMBLE_STRATEGY_BALANCED,
    MODEL_NAME_HW_ENSEMBLE,
    ForecastResult,
)
from app.models import Article, Base, Commercial, Consommation, Depot, Prevision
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


@pytest.fixture(autouse=True)
def deterministic_forecast(monkeypatch: pytest.MonkeyPatch) -> None:
    def build_forecast(
        _history: object,
        horizon: int = 52,
    ) -> ForecastResult:
        prediction = [7.0] * horizon
        return ForecastResult(
            model_name=MODEL_NAME_HW_ENSEMBLE,
            horizon=horizon,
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
        build_forecast,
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
    child = first["items"][0]["commercial_lines"][0]
    assert child["prevision_qte"] is not None
    assert child["demand_until_expiry_qte"] is not None
    assert child["interval_forecast_qte"] == child["prevision_qte"]
    assert child["incoming_deficit_qte"] == "0"
    assert child["effective_stock_qte"] == "100.000"
    assert child["balance_qte"] is not None
    assert child["manque_qte"] is not None
    assert first["items"][0]["manque_qte"] is not None
    assert child["rupture_level"] in {"high", "medium", "low"}
    assert len(first["items"][0]["commercial_lines"]) == 1


def test_risks_endpoint_extends_forecast_to_latest_expiry_and_reuses_cache(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_evaluable_article(
        db_session,
        article_id_suffix=6,
        nomenclature="PYTEST RISK API DYNAMIC EXPIRY",
        dci="PYTEST RISK API DYNAMIC EXPIRY DCI",
        expiry_date=date(2028, 6, 30),
    )

    first_response = client.post(
        "/api/v1/risks/evaluate?page=1&page_size=10"
        "&search=PYTEST%20RISK%20API%20DYNAMIC%20EXPIRY"
    )
    first_count = db_session.scalar(select(func.count(Prevision.id_prevision)))
    second_response = client.post(
        "/api/v1/risks/evaluate?page=1&page_size=10"
        "&search=PYTEST%20RISK%20API%20DYNAMIC%20EXPIRY"
    )
    second_count = db_session.scalar(select(func.count(Prevision.id_prevision)))

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    first = first_response.json()
    second = second_response.json()
    item = first["items"][0]
    child = item["commercial_lines"][0]
    assert item["article_id"] == article.id_article
    assert item["forecast"]["forecast_end"] >= "2028-06-30"
    assert child["calculation_status"] == "forecast"
    assert child["demand_until_expiry_qte"] is not None
    assert child["rupture_level"] in {"high", "medium", "low"}
    assert first["forecasts_generated"] == 1
    assert second["cache_hits"] == 1
    assert first_count is not None and first_count > 52
    assert second_count == first_count


def test_risks_endpoint_serializes_multi_line_deficit_fields(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_evaluable_article(
        db_session,
        article_id_suffix=7,
        nomenclature="PYTEST RISK API MULTI DEFICIT",
        dci="PYTEST RISK API MULTI DEFICIT DCI",
        stock=1,
        expiry_date=date(2026, 2, 11),
    )
    depot = db_session.get(Depot, 8_900_001)
    assert depot is not None
    db_session.add(
        Commercial(
            idarticulo=8_900_107,
            articulo="PYTEST RISK API COMMERCIAL MULTI SECOND",
            stock=1,
            prix=Decimal("1.0000"),
            lot="LOT-MULTI-SECOND",
            date_peremption=date(2026, 2, 15),
            code_depot=depot.code_depot,
            id_article=article.id_article,
        )
    )
    db_session.commit()

    response = client.post(
        "/api/v1/risks/evaluate?page=1&page_size=10"
        "&search=PYTEST%20RISK%20API%20MULTI%20DEFICIT"
    )

    assert response.status_code == 200
    item = response.json()["items"][0]
    first, second = item["commercial_lines"]
    assert first["prevision_qte"] == first["interval_forecast_qte"]
    assert first["incoming_deficit_qte"] == "0.000"
    assert first["balance_qte"].startswith("-")
    assert first["manque_qte"] != "0.000"
    assert Decimal(first["expiry_risk_percent"]) >= 0
    assert second["incoming_deficit_qte"] != "0.000"
    assert second["effective_stock_qte"].startswith("-")
    assert second["balance_qte"].startswith("-")
    assert second["manque_qte"] != "0.000"
    assert second["rupture_level"] == "high"
    assert item["shortage"]["level"] == "high"
    assert item["manque_qte"] == second["manque_qte"]
    assert Decimal(second["expiry_risk_percent"]) >= 0
    assert Decimal(item["expiry"]["worst_percent"]) >= 0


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
