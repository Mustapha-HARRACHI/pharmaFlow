from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.ml.forecasting import (
    ENSEMBLE_STRATEGY_BALANCED,
    MODEL_NAME_HW_ENSEMBLE,
    ForecastResult,
)
from app.models import Article, Base, Consommation, Prevision
from app.repositories import prevision_repository
from app.repositories.prevision_repository import ForecastRow
from app.services import forecast_service


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection: object, _: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def _create_article(
    db: Session,
    *,
    famille_code: int = 900,
    suffix: str = "ELIGIBLE",
) -> Article:
    article = Article(
        dci=f"PYTEST FORECAST {suffix}",
        nomenclature=f"PYTEST FORECAST ARTICLE {suffix}",
        famille_code=famille_code,
        chaine_froid=False,
        active=True,
    )
    db.add(article)
    db.flush()
    return article


def _add_weekly_consumptions(
    db: Session,
    article: Article,
    *,
    weeks: int,
    quantity: str = "10.000",
    start: date = date(2026, 1, 5),
) -> list[Consommation]:
    rows = [
        Consommation(
            famille_code=article.famille_code,
            article=article.nomenclature,
            qte=Decimal(quantity),
            date_consommation=start + timedelta(weeks=week),
        )
        for week in range(weeks)
    ]
    db.add_all(rows)
    db.flush()
    return rows


def _fake_model_result(quantity: float = 10.0) -> ForecastResult:
    prediction = [quantity] * 52
    return ForecastResult(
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


def test_non_900_article_is_rejected_without_prevision_rows(
    db_session: Session,
) -> None:
    article = _create_article(db_session, famille_code=901, suffix="NON900")
    _add_weekly_consumptions(db_session, article, weeks=5)
    db_session.commit()

    with pytest.raises(
        forecast_service.ForecastEligibilityError,
        match="famille 900",
    ):
        forecast_service.forecast_article(db_session, article.id_article)

    assert db_session.scalar(select(func.count(Prevision.id_prevision))) == 0


def test_insufficient_positive_weeks_are_rejected_without_prevision_rows(
    db_session: Session,
) -> None:
    article = _create_article(db_session, suffix="INSUFFICIENT")
    _add_weekly_consumptions(db_session, article, weeks=4)
    db_session.commit()

    with pytest.raises(
        forecast_service.ForecastEligibilityError,
        match="5 semaines",
    ):
        forecast_service.forecast_article(db_session, article.id_article)

    assert db_session.scalar(select(func.count(Prevision.id_prevision))) == 0


def test_cache_miss_runs_model_saves_52_rows_and_returns_weekly_data(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    article = _create_article(db_session)
    _add_weekly_consumptions(db_session, article, weeks=5)
    db_session.commit()
    calls = 0

    def fake_forecast(*_: object, **__: object) -> ForecastResult:
        nonlocal calls
        calls += 1
        return _fake_model_result()

    monkeypatch.setattr(
        forecast_service,
        "forecast_holt_winters_ensemble",
        fake_forecast,
    )

    response = forecast_service.forecast_article(db_session, article.id_article)

    assert calls == 1
    assert response.from_cache is False
    assert response.horizon_weeks == 52
    assert len(response.history_weekly) == 5
    assert len(response.forecast_weekly) == 52
    assert response.history_until_week_end == date(2026, 2, 8)
    assert response.source_consumption_count == 5
    assert response.source_consumption_total_qte == Decimal("50.000")
    assert response.stock_securite == Decimal("0.000")
    assert response.point_cmd == Decimal("260.000")
    assert response.point_cmd >= response.stock_securite
    assert db_session.scalar(select(func.count(Prevision.id_prevision))) == 52
    assert db_session.scalar(select(func.count(Consommation.id_consommation))) == 5

    for index, point in enumerate(response.forecast_weekly):
        expected_start = date(2026, 2, 9) + timedelta(weeks=index)
        assert point.week_start == expected_start
        assert point.week_start.weekday() == 0
        assert point.week_end == expected_start + timedelta(days=6)
        assert point.week_end.weekday() == 6


def test_stock_parameters_use_sample_standard_deviation(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    article = _create_article(db_session, suffix="STOCK FORMULA")
    for week, quantity in enumerate(("10", "12", "14", "16", "18")):
        _add_weekly_consumptions(
            db_session,
            article,
            weeks=1,
            quantity=quantity,
            start=date(2026, 1, 5) + timedelta(weeks=week),
        )
    db_session.commit()
    monkeypatch.setattr(
        forecast_service,
        "forecast_holt_winters_ensemble",
        lambda *_args, **_kwargs: _fake_model_result(quantity=10),
    )

    response = forecast_service.forecast_article(db_session, article.id_article)

    # Sample variance for [10, 12, 14, 16, 18] is 10.
    expected_stock = (
        Decimal("1.65") * Decimal("10").sqrt() * Decimal("26").sqrt()
    ).quantize(Decimal("0.001"))
    assert response.stock_securite == expected_stock
    assert response.point_cmd == (expected_stock + Decimal("260.000"))


def test_cache_hit_does_not_rerun_model(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    article = _create_article(db_session)
    _add_weekly_consumptions(db_session, article, weeks=5)
    db_session.commit()
    calls = 0

    def fake_forecast(*_: object, **__: object) -> ForecastResult:
        nonlocal calls
        calls += 1
        return _fake_model_result()

    monkeypatch.setattr(
        forecast_service,
        "forecast_holt_winters_ensemble",
        fake_forecast,
    )

    first = forecast_service.forecast_article(db_session, article.id_article)
    second = forecast_service.forecast_article(db_session, article.id_article)

    assert first.from_cache is False
    assert second.from_cache is True
    assert calls == 1
    assert db_session.scalar(select(func.count(Prevision.id_prevision))) == 52


def test_concurrent_insert_conflict_rolls_back_and_returns_cached_rows(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    article = _create_article(db_session, suffix="CONCURRENT")
    _add_weekly_consumptions(db_session, article, weeks=5)
    history_until_week_end = date(2026, 2, 8)
    first_forecast_week_start = date(2026, 2, 9)
    forecast_rows = [
        ForecastRow(
            week_start=first_forecast_week_start + timedelta(weeks=index),
            week_end=first_forecast_week_start + timedelta(weeks=index, days=6),
            qte_prevue=Decimal("10.000"),
        )
        for index in range(52)
    ]
    prevision_repository.save_previsions(
        db_session,
        id_article=article.id_article,
        model_name=MODEL_NAME_HW_ENSEMBLE,
        classe="smooth",
        history_until_week_end=history_until_week_end,
        source_consumption_count=5,
        source_consumption_total_qte=Decimal("50.000"),
        stock_securite=Decimal("0.000"),
        point_cmd=Decimal("260.000"),
        forecast_rows=forecast_rows,
    )
    db_session.commit()

    original_cache_lookup = prevision_repository.get_valid_cached_previsions
    lookup_calls = 0

    def cache_lookup(*args: object, **kwargs: object) -> list[Prevision]:
        nonlocal lookup_calls
        lookup_calls += 1
        if lookup_calls == 1:
            return []
        return original_cache_lookup(*args, **kwargs)

    def conflicting_save(*_: object, **__: object) -> list[Prevision]:
        raise IntegrityError("concurrent insert", {}, Exception("unique conflict"))

    monkeypatch.setattr(
        prevision_repository,
        "get_valid_cached_previsions",
        cache_lookup,
    )
    monkeypatch.setattr(prevision_repository, "save_previsions", conflicting_save)
    monkeypatch.setattr(
        forecast_service,
        "forecast_holt_winters_ensemble",
        lambda *_args, **_kwargs: _fake_model_result(),
    )

    response = forecast_service.forecast_article(db_session, article.id_article)

    assert response.from_cache is True
    assert lookup_calls == 2
    assert len(response.forecast_weekly) == 52
    assert db_session.scalar(select(func.count(Prevision.id_prevision))) == 52


def test_changed_history_end_invalidates_cache(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    article = _create_article(db_session)
    _add_weekly_consumptions(db_session, article, weeks=5)
    db_session.commit()
    calls = 0

    def fake_forecast(*_: object, **__: object) -> ForecastResult:
        nonlocal calls
        calls += 1
        return _fake_model_result()

    monkeypatch.setattr(forecast_service, "forecast_holt_winters_ensemble", fake_forecast)
    first = forecast_service.forecast_article(db_session, article.id_article)
    _add_weekly_consumptions(
        db_session,
        article,
        weeks=1,
        start=date(2026, 2, 9),
    )
    db_session.commit()

    second = forecast_service.forecast_article(db_session, article.id_article)

    assert first.history_until_week_end == date(2026, 2, 8)
    assert second.history_until_week_end == date(2026, 2, 15)
    assert second.from_cache is False
    assert calls == 2
    assert db_session.scalar(select(func.count(Prevision.id_prevision))) == 104


def test_changed_source_count_invalidates_cache(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    article = _create_article(db_session)
    _add_weekly_consumptions(db_session, article, weeks=5)
    db_session.commit()
    calls = 0

    def fake_forecast(*_: object, **__: object) -> ForecastResult:
        nonlocal calls
        calls += 1
        return _fake_model_result()

    monkeypatch.setattr(forecast_service, "forecast_holt_winters_ensemble", fake_forecast)
    first = forecast_service.forecast_article(db_session, article.id_article)
    db_session.add(
        Consommation(
            famille_code=article.famille_code,
            article=article.nomenclature,
            qte=Decimal("0.000"),
            date_consommation=date(2026, 2, 2),
        )
    )
    db_session.commit()

    second = forecast_service.forecast_article(db_session, article.id_article)

    assert first.source_consumption_count == 5
    assert second.source_consumption_count == 6
    assert second.source_consumption_total_qte == first.source_consumption_total_qte
    assert second.from_cache is False
    assert calls == 2


def test_changed_source_total_invalidates_cache(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    article = _create_article(db_session)
    consumptions = _add_weekly_consumptions(db_session, article, weeks=5)
    db_session.commit()
    calls = 0

    def fake_forecast(*_: object, **__: object) -> ForecastResult:
        nonlocal calls
        calls += 1
        return _fake_model_result()

    monkeypatch.setattr(forecast_service, "forecast_holt_winters_ensemble", fake_forecast)
    first = forecast_service.forecast_article(db_session, article.id_article)
    consumptions[0].qte = Decimal("11.000")
    db_session.commit()

    second = forecast_service.forecast_article(db_session, article.id_article)

    assert second.source_consumption_count == first.source_consumption_count
    assert second.history_until_week_end == first.history_until_week_end
    assert second.source_consumption_total_qte == Decimal("51.000")
    assert second.from_cache is False
    assert calls == 2


def test_real_engine_light_integration_returns_52_forecast_weeks(
    db_session: Session,
) -> None:
    article = _create_article(db_session, suffix="REAL ENGINE")
    quantities = ["5", "8", "6", "9", "7"]
    for week, quantity in enumerate(quantities):
        _add_weekly_consumptions(
            db_session,
            article,
            weeks=1,
            quantity=quantity,
            start=date(2026, 1, 5) + timedelta(weeks=week),
        )
    db_session.commit()

    response = forecast_service.forecast_article(db_session, article.id_article)

    assert response.from_cache is False
    assert len(response.forecast_weekly) == 52
    assert all(point.qte_prevue >= 0 for point in response.forecast_weekly)
