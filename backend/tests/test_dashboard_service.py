from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import (
    Article,
    Base,
    Commercial,
    Consommation,
    Depot,
    Prevision,
)
from app.services import dashboard_service, forecast_service
from app.services.demand_analysis_service import get_week_bounds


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


def _create_forecastable_article(
    db: Session,
    *,
    nomenclature: str,
    with_cache: bool,
) -> Article:
    depot = db.get(Depot, 700)
    if depot is None:
        depot = Depot(code_depot=700, depot="DASHBOARD CENTRAL")
        db.add(depot)
        db.flush()

    article = Article(
        dci=f"{nomenclature} DCI",
        nomenclature=nomenclature,
        famille_code=900,
        chaine_froid=False,
        active=True,
    )
    db.add(article)
    db.flush()
    db.add(
        Commercial(
            idarticulo=700_000 + article.id_article,
            articulo=f"{nomenclature} COMMERCIAL",
            stock=25,
            prix=Decimal("3.0000"),
            lot="DASHBOARD-LOT",
            date_peremption=date(2026, 6, 30),
            code_depot=depot.code_depot,
            id_article=article.id_article,
        )
    )
    consumptions = [
        Consommation(
            famille_code=900,
            article=nomenclature,
            qte=Decimal("10.000"),
            date_consommation=date(2026, 1, 5) + timedelta(weeks=week),
        )
        for week in range(5)
    ]
    db.add_all(consumptions)
    db.flush()

    if with_cache:
        latest_consumption_date = consumptions[-1].date_consommation
        _, history_until_week_end = get_week_bounds(
            latest_consumption_date
        )
        first_week_start = history_until_week_end + timedelta(days=1)
        db.add_all(
            [
                Prevision(
                    id_article=article.id_article,
                    week_start=first_week_start + timedelta(weeks=index),
                    week_end=first_week_start
                    + timedelta(weeks=index, days=6),
                    qte_prevue=Decimal("7.000"),
                    model_name="dashboard_test_model",
                    classe="smooth",
                    history_until_week_end=history_until_week_end,
                    source_consumption_count=5,
                    source_consumption_total_qte=Decimal("50.000"),
                    stock_securite=Decimal("5.000"),
                    point_cmd=Decimal("20.000"),
                )
                for index in range(52)
            ]
        )
    db.commit()
    return article


def test_dashboard_never_calls_forecast_generation(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create_forecastable_article(
        db_session,
        nomenclature="DASHBOARD NO FORECAST CALL",
        with_cache=True,
    )

    def fail_if_called(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("dashboard must not generate forecasts")

    monkeypatch.setattr(
        forecast_service,
        "forecast_article",
        fail_if_called,
    )

    response = dashboard_service.get_dashboard_overview(db_session)

    assert response.status.forecast_generation_triggered is False
    assert response.forecasting.cached_articles == 1
    assert response.risks.evaluated_articles == 1
    assert len(response.charts.monthly_consumption) == 2
    assert response.covered.consumption_quantity == sum(
        (
            point.quantity
            for point in response.charts.monthly_consumption
        ),
        Decimal("0"),
    )
    assert response.consumption.historical_value == Decimal("150.0000000000")


def test_dashboard_is_read_only(
    db_session: Session,
) -> None:
    _create_forecastable_article(
        db_session,
        nomenclature="DASHBOARD READ ONLY",
        with_cache=True,
    )
    before = db_session.scalar(select(func.count(Prevision.id_prevision)))

    dashboard_service.get_dashboard_overview(db_session)

    after = db_session.scalar(select(func.count(Prevision.id_prevision)))
    assert before == 52
    assert after == before
    assert not db_session.new
    assert not db_session.dirty
    assert not db_session.deleted


def test_dashboard_reports_partial_risk_coverage_without_cache(
    db_session: Session,
) -> None:
    _create_forecastable_article(
        db_session,
        nomenclature="DASHBOARD CACHED",
        with_cache=True,
    )
    _create_forecastable_article(
        db_session,
        nomenclature="DASHBOARD MISSING CACHE",
        with_cache=False,
    )

    response = dashboard_service.get_dashboard_overview(db_session)

    assert response.status.risk_coverage == "partial"
    assert response.forecasting.forecastable_articles == 2
    assert response.forecasting.cached_articles == 1
    assert response.risks.evaluated_articles == 0
    assert response.risks.unevaluated_articles == 2
    assert sum(
        (point.quantity for point in response.charts.monthly_consumption),
        Decimal("0"),
    ) == Decimal("100.000")
    assert response.covered.consumption_quantity == Decimal("0")
    assert response.expiry_horizons.expired_or_due == 0
    assert response.priority_items.shortage == []
    assert response.priority_items.expiry == []
    assert response.consumption.historical_value == Decimal("300.0000000000")
    assert len(response.charts.top_consumption_value) == 2


def test_dashboard_historical_kpis_do_not_depend_on_forecast_coverage(
    db_session: Session,
) -> None:
    _create_forecastable_article(
        db_session,
        nomenclature="DASHBOARD UNCACHED HISTORICAL",
        with_cache=False,
    )

    response = dashboard_service.get_dashboard_overview(db_session)

    assert response.status.risk_coverage == "partial"
    assert response.forecasting.forecastable_articles == 1
    assert response.forecasting.cached_articles == 0
    assert response.covered.total_articles == 0
    assert response.covered.stock_value == Decimal("0")
    assert response.covered.consumption_quantity == Decimal("0")

    assert response.inventory.total_articles == 1
    assert response.inventory.commercial_lines == 1
    assert response.inventory.stock_value_total == Decimal("75.0000")
    assert response.consumption.total_quantity == Decimal("50.000")
    assert response.consumption.last_12_months_quantity == Decimal("50.000")
    assert response.consumption.historical_value == Decimal("150.0000000000")
    assert sum(
        (point.quantity for point in response.charts.monthly_consumption),
        Decimal("0"),
    ) == Decimal("50.000")
    assert len(response.charts.top_stock_value) == 1
    assert len(response.charts.top_consumption_value) == 1


def test_generate_next_forecast_cache_does_not_start_without_articles(
    db_session: Session,
) -> None:
    response = dashboard_service.generate_next_forecast_cache(db_session)

    assert response.generated is False
    assert response.completed is True
    assert response.cached_articles == 0
    assert response.forecastable_articles == 0


def test_generate_next_forecast_cache_does_not_start_without_consumptions(
    db_session: Session,
) -> None:
    depot = Depot(code_depot=701, depot="DASHBOARD NO CONSUMPTION DEPOT")
    article = Article(
        dci="DASHBOARD NO CONSUMPTION DCI",
        nomenclature="DASHBOARD NO CONSUMPTION",
        famille_code=900,
        chaine_froid=False,
        active=True,
    )
    db_session.add_all([depot, article])
    db_session.flush()
    db_session.add(
        Commercial(
            idarticulo=701_001,
            articulo="DASHBOARD NO CONSUMPTION COMMERCIAL",
            stock=5,
            prix=Decimal("2.0000"),
            code_depot=depot.code_depot,
            id_article=article.id_article,
        )
    )
    db_session.commit()

    response = dashboard_service.generate_next_forecast_cache(db_session)

    assert response.generated is False
    assert response.completed is True
    assert response.cached_articles == 0
    assert response.forecastable_articles == 0


def test_generate_next_forecast_cache_does_not_regenerate_complete_cache(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create_forecastable_article(
        db_session,
        nomenclature="DASHBOARD COMPLETE CACHE",
        with_cache=True,
    )

    def fail_if_called(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("complete coverage must not generate forecasts")

    monkeypatch.setattr(
        forecast_service,
        "forecast_article",
        fail_if_called,
    )

    response = dashboard_service.generate_next_forecast_cache(db_session)

    assert response.generated is False
    assert response.completed is True
    assert response.cached_articles == 1
    assert response.forecastable_articles == 1


def test_dashboard_empty_state_has_complete_response_shape(
    db_session: Session,
) -> None:
    response = dashboard_service.get_dashboard_overview(db_session)

    assert response.reference_date is None
    assert response.status.risk_coverage == "none"
    assert response.inventory.total_articles == 0
    assert response.inventory.stock_value_total == Decimal("0")
    assert response.covered.total_articles == 0
    assert response.covered.stock_value == Decimal("0")
    assert response.covered.consumption_value == Decimal("0")
    assert response.consumption.total_quantity == Decimal("0")
    assert response.consumption.historical_value == Decimal("0")
    assert response.forecasting.forecastable_articles == 0
    assert response.risks.evaluated_articles == 0
    assert response.expiry_horizons.expired_or_due == 0
    assert response.charts.monthly_consumption == []
    assert response.charts.families_distribution == []
    assert response.charts.depots_distribution == []
    assert response.charts.top_consumption_value == []
    assert response.priority_items.shortage == []
    assert response.priority_items.expiry == []
    assert response.detail_lists.shortage_high == []
    assert response.detail_lists.expiry_high == []
