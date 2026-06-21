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
    def fake_forecast(
        _history: object,
        horizon: int = 52,
    ) -> ForecastResult:
        prediction = [10.0] * horizon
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
        fake_forecast,
    )


def _create_article(
    db: Session,
    *,
    famille_code: int = 900,
    weeks: int = 5,
) -> Article:
    article = Article(
        dci="PYTEST FORECAST API",
        nomenclature=f"PYTEST FORECAST API {famille_code} {weeks}",
        famille_code=famille_code,
        chaine_froid=False,
        active=True,
    )
    db.add(article)
    db.flush()
    db.add_all(
        [
            Consommation(
                famille_code=famille_code,
                article=article.nomenclature,
                qte=Decimal("10.000"),
                date_consommation=date(2026, 1, 5) + timedelta(weeks=week),
            )
            for week in range(weeks)
        ]
    )
    db.commit()
    return article


def _add_commercial(
    db: Session,
    article: Article,
    *,
    line_id: int,
    expiry_date: date | None,
) -> Commercial:
    depot = db.get(Depot, 9_980_001)
    if depot is None:
        depot = Depot(code_depot=9_980_001, depot="PYTEST FORECAST API DEPOT")
        db.add(depot)
        db.flush()
    commercial = Commercial(
        idarticulo=line_id,
        articulo=f"PYTEST FORECAST API COMMERCIAL {line_id}",
        stock=100,
        prix=Decimal("1.0000"),
        lot=f"LOT-{line_id}",
        date_peremption=expiry_date,
        code_depot=depot.code_depot,
        id_article=article.id_article,
    )
    db.add(commercial)
    db.commit()
    return commercial


def test_forecast_endpoint_returns_404_for_missing_article(client: TestClient) -> None:
    response = client.post("/api/v1/articles/999999999/forecast")

    assert response.status_code == 404
    assert response.json()["detail"] == "Article introuvable."


def test_forecast_endpoint_rejects_non_900_article(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_article(db_session, famille_code=901)

    response = client.post(f"/api/v1/articles/{article.id_article}/forecast")

    assert response.status_code == 400
    assert "famille 900" in response.json()["detail"]
    assert db_session.scalar(select(func.count(Prevision.id_prevision))) == 0


def test_forecast_endpoint_rejects_insufficient_history(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_article(db_session, weeks=4)

    response = client.post(f"/api/v1/articles/{article.id_article}/forecast")

    assert response.status_code == 400
    assert "5 semaines" in response.json()["detail"]
    assert db_session.scalar(select(func.count(Prevision.id_prevision))) == 0


def test_forecast_endpoint_returns_52_weeks_and_uses_cache(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_article(db_session)

    first_response = client.post(f"/api/v1/articles/{article.id_article}/forecast")
    second_response = client.post(f"/api/v1/articles/{article.id_article}/forecast")

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    first = first_response.json()
    second = second_response.json()
    assert set(first) == {
        "article_id",
        "model_name",
        "ensemble_strategy",
        "horizon_mode",
        "horizon_weeks",
        "reference_date",
        "latest_expiry_date",
        "target_date",
        "forecast_until_week_end",
        "from_cache",
        "classe",
        "adi",
        "cv2",
        "positive_weeks",
        "history_until_week_end",
        "source_consumption_count",
        "source_consumption_total_qte",
        "stock_securite",
        "point_cmd",
        "parameters",
        "history_weekly",
        "forecast_weekly",
    }
    assert first["article_id"] == article.id_article
    assert first["model_name"] == MODEL_NAME_HW_ENSEMBLE
    assert first["ensemble_strategy"] == ENSEMBLE_STRATEGY_BALANCED
    assert first["horizon_mode"] == "next_year"
    assert first["horizon_weeks"] == 52
    assert first["reference_date"] == "2026-02-02"
    assert first["latest_expiry_date"] is None
    assert first["target_date"] is None
    assert first["forecast_until_week_end"] == "2027-02-07"
    assert first["from_cache"] is False
    assert second["from_cache"] is True
    assert len(first["history_weekly"]) == 5
    assert len(first["forecast_weekly"]) == 52
    assert first["parameters"] == {
        "lead_time_weeks": 26,
        "safety_factor": "1.65",
        "sigma_delay": "0",
    }
    assert db_session.scalar(select(func.count(Prevision.id_prevision))) == 52


def test_forecast_endpoint_accepts_explicit_next_year_mode(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_article(db_session)

    response = client.post(
        f"/api/v1/articles/{article.id_article}/forecast",
        params={"horizon_mode": "next_year"},
    )

    assert response.status_code == 200
    assert response.json()["horizon_mode"] == "next_year"
    assert response.json()["horizon_weeks"] == 52


def test_forecast_endpoint_expiry_mode_uses_latest_expiry(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_article(db_session)
    _add_commercial(
        db_session,
        article,
        line_id=9_980_101,
        expiry_date=date(2028, 11, 30),
    )
    _add_commercial(
        db_session,
        article,
        line_id=9_980_102,
        expiry_date=date(2030, 7, 31),
    )

    response = client.post(
        f"/api/v1/articles/{article.id_article}/forecast",
        params={"horizon_mode": "expiry_date"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["horizon_mode"] == "expiry_date"
    assert payload["latest_expiry_date"] == "2030-07-31"
    assert payload["target_date"] == "2030-07-31"
    assert len(payload["forecast_weekly"]) == payload["horizon_weeks"]
    assert (
        payload["forecast_weekly"][-1]["week_start"]
        <= payload["target_date"]
        <= payload["forecast_weekly"][-1]["week_end"]
    )


def test_forecast_endpoint_expiry_mode_requires_expiry_date(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_article(db_session)

    response = client.post(
        f"/api/v1/articles/{article.id_article}/forecast",
        params={"horizon_mode": "expiry_date"},
    )

    assert response.status_code == 400
    assert "date de péremption" in response.json()["detail"]


def test_article_view_contract_remains_unchanged(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_article(db_session)

    response = client.get(f"/api/v1/articles/{article.id_article}/view")

    assert response.status_code == 200
    assert set(response.json()) == {
        "article",
        "stock_summary",
        "commercial_lines",
        "consumptions",
        "abc_class",
        "demand_profile",
        "can_forecast",
    }
