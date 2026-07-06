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
from app.models import (
    Article,
    ArticleRisk,
    ArticleRiskLine,
    Base,
    Commercial,
    Consommation,
    Depot,
    Prevision,
)
from app.services import coverage_service, forecast_service, risk_service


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


def _complete_coverage(db: Session) -> None:
    coverage_service.run_coverage_to_completion(
        max_steps=20,
        session_factory=sessionmaker(bind=db.get_bind()),
    )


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
    _complete_coverage(db_session)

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
    assert first["forecasts_generated"] == 0
    assert first["cache_hits"] == 1
    assert second["forecasts_generated"] == 0
    assert second["cache_hits"] == 1
    assert first["results_ready"] is True
    assert first["items"][0]["article_id"] == article.id_article
    assert first["items"][0]["stock_total"] == "100.000"
    assert first["items"][0]["prevision_qte"] is not None
    assert first["items"][0]["manque_qte"] is not None
    assert first["items"][0]["shortage_level"] in {"Élevé", "Moyen", "Faible"}
    assert first["items"][0]["shortage_rank"] in {1, 2, 3}
    assert first["items"][0]["stock_min_trad"] is not None
    assert first["items"][0]["stock_max_trad"] is not None
    assert first["items"][0]["point_cmd_trad"] is not None
    assert "payload" not in first["items"][0]
    assert first["items"][0]["commercial_lines_count"] == 1
    assert len(first["items"][0]["commercial_lines"]) == 1
    assert first["items"][0]["commercial_lines"][0]["articulo"] == "PYTEST RISK API COMMERCIAL 1"
    assert first["items"][0]["commercial_lines"][0]["shortage_level"] in {
        "Élevé",
        "Moyen",
        "Faible",
        "Inconnu",
    }
    assert db_session.scalar(select(func.count(ArticleRisk.id))) == 1
    assert db_session.scalar(select(func.count(ArticleRiskLine.id))) == 1
    cached = db_session.scalar(select(ArticleRisk).where(ArticleRisk.id_article == article.id_article))
    assert cached is not None
    assert cached.shortage_level in {"Élevé", "Moyen", "Faible"}
    assert cached.shortage_rank in {1, 2, 3}
    assert cached.stock_min_trad is not None
    assert cached.stock_max_trad is not None
    assert cached.point_cmd_trad is not None


def test_risks_endpoint_normalizes_existing_english_shortage_cache(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_evaluable_article(
        db_session,
        article_id_suffix=13,
        nomenclature="PYTEST RISK API ENGLISH CACHE",
        dci="PYTEST RISK API ENGLISH CACHE DCI",
    )
    _complete_coverage(db_session)
    cached = db_session.scalar(
        select(ArticleRisk).where(ArticleRisk.id_article == article.id_article)
    )
    assert cached is not None
    cached.shortage_level = "medium"
    cached.shortage_rank = 0
    db_session.commit()

    response = client.post(
        "/api/v1/risks/evaluate?page=1&page_size=10"
        "&search=PYTEST%20RISK%20API%20ENGLISH%20CACHE"
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["items"][0]["shortage_level"] == "Moyen"
    assert payload["items"][0]["shortage_rank"] == 2
    db_session.refresh(cached)
    assert cached.shortage_level == "Moyen"
    assert cached.shortage_rank == 2


def test_risks_endpoint_returns_null_traditional_columns(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_evaluable_article(
        db_session,
        article_id_suffix=14,
        nomenclature="PYTEST RISK API NULL TRAD",
        dci="PYTEST RISK API NULL TRAD DCI",
    )
    _complete_coverage(db_session)
    cached = db_session.scalar(
        select(ArticleRisk).where(ArticleRisk.id_article == article.id_article)
    )
    assert cached is not None
    cached.stock_min_trad = None
    cached.stock_max_trad = None
    cached.point_cmd_trad = None
    db_session.commit()

    response = client.post(
        "/api/v1/risks/evaluate?page=1&page_size=10"
        "&search=PYTEST%20RISK%20API%20NULL%20TRAD"
    )

    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["stock_min_trad"] is None
    assert item["stock_max_trad"] is None
    assert item["point_cmd_trad"] is None
    assert "payload" not in item
    assert "payload" not in item["commercial_lines"][0]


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
    _complete_coverage(db_session)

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
    assert item["article_id"] == article.id_article
    assert item["nearest_expiry_date"] == "2028-06-30"
    assert item["risk_expiration_percentage"] is not None
    assert first["forecasts_generated"] == 0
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
    _complete_coverage(db_session)

    response = client.post(
        "/api/v1/risks/evaluate?page=1&page_size=10"
        "&search=PYTEST%20RISK%20API%20MULTI%20DEFICIT"
    )

    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["shortage_level"] == "Élevé"
    assert item["shortage_rank"] == 3
    assert item["manque_qte"] != "0.000"
    assert Decimal(item["risk_expiration_percentage"]) >= 0
    assert [line["idarticulo"] for line in item["commercial_lines"]] == [
        8_900_007,
        8_900_107,
    ]
    assert item["commercial_lines"][0]["expiry_date"] == "2026-02-11"
    assert item["commercial_lines"][1]["expiry_date"] == "2026-02-15"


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
    _complete_coverage(db_session)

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
    _complete_coverage(db_session)

    response = client.post(
        "/api/v1/risks/evaluate?page=1&page_size=1"
        "&search=PYTEST%20RISK%20API%20SORT"
        "&sort_by=stock_total&sort_dir=desc"
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 2
    assert payload["items"][0]["article_id"] == high_stock.id_article


def test_risks_endpoint_default_sort_uses_expiry_then_shortage_rank(
    client: TestClient,
    db_session: Session,
) -> None:
    first_date_low = _create_evaluable_article(
        db_session,
        article_id_suffix=8,
        nomenclature="PYTEST RISK API DEFAULT SORT LOW",
        dci="PYTEST RISK API DEFAULT SORT LOW DCI",
        expiry_date=date(2026, 3, 30),
    )
    first_date_high = _create_evaluable_article(
        db_session,
        article_id_suffix=9,
        nomenclature="PYTEST RISK API DEFAULT SORT HIGH",
        dci="PYTEST RISK API DEFAULT SORT HIGH DCI",
        expiry_date=date(2026, 3, 30),
    )
    missing_date = _create_evaluable_article(
        db_session,
        article_id_suffix=10,
        nomenclature="PYTEST RISK API DEFAULT SORT NULL",
        dci="PYTEST RISK API DEFAULT SORT NULL DCI",
        expiry_date=None,
    )
    _complete_coverage(db_session)
    for article_id, level, rank in (
        (first_date_low.id_article, "Faible", 1),
        (first_date_high.id_article, "Élevé", 3),
        (missing_date.id_article, "Élevé", 3),
    ):
        row = db_session.scalar(
            select(ArticleRisk).where(ArticleRisk.id_article == article_id)
        )
        assert row is not None
        row.shortage_level = level
        row.shortage_rank = rank
    db_session.commit()

    response = client.post(
        "/api/v1/risks/evaluate?page=1&page_size=10"
        "&search=PYTEST%20RISK%20API%20DEFAULT%20SORT"
    )

    assert response.status_code == 200
    payload = response.json()
    assert [item["article_id"] for item in payload["items"]] == [
        first_date_high.id_article,
        first_date_low.id_article,
        missing_date.id_article,
    ]

    explicit_date_response = client.post(
        "/api/v1/risks/evaluate?page=1&page_size=10"
        "&search=PYTEST%20RISK%20API%20DEFAULT%20SORT"
        "&sort_by=nearest_expiry_date&sort_dir=asc"
    )

    assert explicit_date_response.status_code == 200
    explicit_payload = explicit_date_response.json()
    assert [item["article_id"] for item in explicit_payload["items"]] == [
        first_date_high.id_article,
        first_date_low.id_article,
        missing_date.id_article,
    ]


def test_risks_status_complete_forecast_but_empty_risk_cache_starts_preparation(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create_evaluable_article(
        db_session,
        article_id_suffix=11,
        nomenclature="PYTEST RISK API EMPTY CACHE",
        dci="PYTEST RISK API EMPTY CACHE DCI",
    )
    _complete_coverage(db_session)
    db_session.query(ArticleRiskLine).delete()
    db_session.query(ArticleRisk).delete()
    db_session.commit()
    preparation_requested: list[bool] = []

    def fake_ensure_risk_cache(
        db: Session,
        *,
        run_in_background: bool,
    ) -> risk_service.RiskCacheEnsureResult:
        preparation_requested.append(run_in_background)
        return risk_service.RiskCacheEnsureResult(
            status=coverage_service.get_coverage_status(db),
            started=True,
            refreshed=0,
        )

    monkeypatch.setattr(risk_service, "ensure_risk_cache", fake_ensure_risk_cache)

    status_response = client.get("/api/v1/risks/coverage-status")

    assert status_response.status_code == 200
    status_payload = status_response.json()
    assert status_payload["coverage_percent"] == 100
    assert status_payload["risk_cache_ready"] is False
    assert status_payload["risk_cache_count"] == 0
    assert status_payload["risk_cache_status"] == "empty"
    assert preparation_requested == [True]


def test_risks_evaluate_complete_forecast_but_empty_risk_cache_builds_cache(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_evaluable_article(
        db_session,
        article_id_suffix=11,
        nomenclature="PYTEST RISK API EMPTY CACHE",
        dci="PYTEST RISK API EMPTY CACHE DCI",
    )
    _complete_coverage(db_session)
    db_session.query(ArticleRiskLine).delete()
    db_session.query(ArticleRisk).delete()
    db_session.commit()

    evaluate_response = client.post(
        "/api/v1/risks/evaluate?page=1&page_size=10"
        "&search=PYTEST%20RISK%20API%20EMPTY%20CACHE"
    )

    assert evaluate_response.status_code == 200
    evaluate_payload = evaluate_response.json()
    assert evaluate_payload["coverage_percent"] == 100
    assert evaluate_payload["risk_cache_ready"] is True
    assert evaluate_payload["risk_cache_status"] == "ready"
    assert evaluate_payload["results_ready"] is True
    assert evaluate_payload["items"][0]["article_id"] == article.id_article
    assert db_session.scalar(select(func.count(ArticleRisk.id))) == 1
    assert db_session.scalar(select(func.count(ArticleRiskLine.id))) == 1


def test_risks_endpoint_stale_risk_cache_requests_rebuild(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    article = _create_evaluable_article(
        db_session,
        article_id_suffix=12,
        nomenclature="PYTEST RISK API STALE CACHE",
        dci="PYTEST RISK API STALE CACHE DCI",
    )
    _complete_coverage(db_session)
    row = db_session.scalar(
        select(ArticleRisk).where(ArticleRisk.id_article == article.id_article)
    )
    assert row is not None
    row.coverage_version = "stale-version"
    db_session.commit()
    preparation_requested: list[bool] = []

    def fake_ensure_risk_cache(
        db: Session,
        *,
        run_in_background: bool,
    ) -> risk_service.RiskCacheEnsureResult:
        preparation_requested.append(run_in_background)
        return risk_service.RiskCacheEnsureResult(
            status=coverage_service.get_coverage_status(db),
            started=True,
            refreshed=0,
        )

    monkeypatch.setattr(risk_service, "ensure_risk_cache", fake_ensure_risk_cache)

    response = client.get("/api/v1/risks/coverage-status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["coverage_percent"] == 100
    assert payload["risk_cache_ready"] is False
    assert payload["risk_cache_count"] == 1
    assert payload["risk_cache_status"] == "stale"
    assert preparation_requested == [True]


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
