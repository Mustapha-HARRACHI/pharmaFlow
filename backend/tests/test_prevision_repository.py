from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Article, Base, Consommation, Prevision
from app.repositories.prevision_repository import (
    ForecastRow,
    get_valid_cached_previsions,
    list_previsions_by_source_signature,
    save_previsions,
)


MODEL_NAME = "pytest_forecast_v1"
HISTORY_UNTIL_WEEK_END = date(2026, 4, 26)
SOURCE_CONSUMPTION_COUNT = 100
SOURCE_CONSUMPTION_TOTAL_QTE = Decimal("1234.500")
STANDARD_FORECAST_WEEKS = 52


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


def _create_article(db: Session) -> Article:
    article = Article(
        dci="PYTEST PREVISION DCI",
        nomenclature="PYTEST PREVISION ARTICLE",
        famille_code=900,
        chaine_froid=False,
        active=True,
    )
    db.add(article)
    db.flush()
    return article


def _forecast_rows(weeks: int = STANDARD_FORECAST_WEEKS) -> list[ForecastRow]:
    first_week_start = date(2026, 4, 27)
    return [
        ForecastRow(
            week_start=first_week_start + timedelta(weeks=week),
            week_end=first_week_start + timedelta(weeks=week, days=6),
            qte_prevue=Decimal(f"{week + 1}.250"),
        )
        for week in range(weeks)
    ]


def _save_forecast(
    db: Session,
    article: Article,
    *,
    forecast_rows: list[ForecastRow] | None = None,
) -> list[Prevision]:
    return save_previsions(
        db,
        id_article=article.id_article,
        model_name=MODEL_NAME,
        classe="smooth",
        history_until_week_end=HISTORY_UNTIL_WEEK_END,
        source_consumption_count=SOURCE_CONSUMPTION_COUNT,
        source_consumption_total_qte=SOURCE_CONSUMPTION_TOTAL_QTE,
        stock_securite=Decimal("25.500"),
        point_cmd=Decimal("125.750"),
        forecast_rows=forecast_rows if forecast_rows is not None else _forecast_rows(),
    )


def test_save_and_fetch_52_previsions_by_exact_signature_in_week_order(
    db_session: Session,
) -> None:
    article = _create_article(db_session)
    rows = list(reversed(_forecast_rows()))

    saved = _save_forecast(db_session, article, forecast_rows=rows)
    fetched = list_previsions_by_source_signature(
        db_session,
        id_article=article.id_article,
        model_name=MODEL_NAME,
        history_until_week_end=HISTORY_UNTIL_WEEK_END,
        source_consumption_count=SOURCE_CONSUMPTION_COUNT,
        source_consumption_total_qte=SOURCE_CONSUMPTION_TOTAL_QTE,
    )

    assert len(saved) == STANDARD_FORECAST_WEEKS
    assert len(fetched) == STANDARD_FORECAST_WEEKS
    assert [row.week_start for row in fetched] == [
        row.week_start for row in _forecast_rows()
    ]
    assert all(isinstance(row.qte_prevue, Decimal) for row in fetched)


@pytest.mark.parametrize(
    (
        "history_until_week_end",
        "source_consumption_count",
        "source_consumption_total_qte",
    ),
    [
        (
            HISTORY_UNTIL_WEEK_END - timedelta(days=7),
            SOURCE_CONSUMPTION_COUNT,
            SOURCE_CONSUMPTION_TOTAL_QTE,
        ),
        (
            HISTORY_UNTIL_WEEK_END,
            SOURCE_CONSUMPTION_COUNT + 1,
            SOURCE_CONSUMPTION_TOTAL_QTE,
        ),
        (
            HISTORY_UNTIL_WEEK_END,
            SOURCE_CONSUMPTION_COUNT,
            SOURCE_CONSUMPTION_TOTAL_QTE + Decimal("0.001"),
        ),
    ],
)
def test_fetch_requires_an_exact_source_signature(
    db_session: Session,
    history_until_week_end: date,
    source_consumption_count: int,
    source_consumption_total_qte: Decimal,
) -> None:
    article = _create_article(db_session)
    _save_forecast(db_session, article)

    rows = list_previsions_by_source_signature(
        db_session,
        id_article=article.id_article,
        model_name=MODEL_NAME,
        history_until_week_end=history_until_week_end,
        source_consumption_count=source_consumption_count,
        source_consumption_total_qte=source_consumption_total_qte,
    )

    assert rows == []


def test_valid_cache_returns_requested_weeks_when_additional_rows_exist(
    db_session: Session,
) -> None:
    article = _create_article(db_session)
    all_rows = _forecast_rows(60)
    expected_week_starts = [row.week_start for row in all_rows[:52]]
    _save_forecast(db_session, article, forecast_rows=all_rows)

    valid_rows = get_valid_cached_previsions(
        db_session,
        id_article=article.id_article,
        model_name=MODEL_NAME,
        history_until_week_end=HISTORY_UNTIL_WEEK_END,
        source_consumption_count=SOURCE_CONSUMPTION_COUNT,
        source_consumption_total_qte=SOURCE_CONSUMPTION_TOTAL_QTE,
        expected_week_starts=expected_week_starts,
    )
    missing_rows = get_valid_cached_previsions(
        db_session,
        id_article=article.id_article,
        model_name=MODEL_NAME,
        history_until_week_end=HISTORY_UNTIL_WEEK_END,
        source_consumption_count=SOURCE_CONSUMPTION_COUNT,
        source_consumption_total_qte=SOURCE_CONSUMPTION_TOTAL_QTE,
        expected_week_starts=[all_rows[-1].week_start + timedelta(weeks=1)],
    )

    assert [row.week_start for row in valid_rows] == expected_week_starts
    assert missing_rows == []


def test_save_supports_dynamic_horizon_lengths(db_session: Session) -> None:
    article = _create_article(db_session)

    saved = _save_forecast(
        db_session,
        article,
        forecast_rows=_forecast_rows(60),
    )

    assert len(saved) == 60


def test_save_rejects_empty_or_duplicate_forecast_weeks(
    db_session: Session,
) -> None:
    article = _create_article(db_session)
    duplicate_rows = _forecast_rows(2)
    duplicate_rows[1] = ForecastRow(
        week_start=duplicate_rows[0].week_start,
        week_end=duplicate_rows[0].week_end,
        qte_prevue=Decimal("2.000"),
    )

    with pytest.raises(ValueError, match="At least one"):
        _save_forecast(db_session, article, forecast_rows=[])
    with pytest.raises(ValueError, match="unique"):
        _save_forecast(db_session, article, forecast_rows=duplicate_rows)


def test_unique_constraint_blocks_duplicate_signature_and_week(
    db_session: Session,
) -> None:
    article = _create_article(db_session)
    _save_forecast(db_session, article)
    db_session.commit()

    with pytest.raises(IntegrityError):
        _save_forecast(db_session, article)
    db_session.rollback()

    assert db_session.scalar(select(func.count(Prevision.id_prevision))) == STANDARD_FORECAST_WEEKS


@pytest.mark.parametrize(
    ("field_name", "invalid_value"),
    [
        ("qte_prevue", Decimal("-0.001")),
        ("stock_securite", Decimal("-0.001")),
        ("point_cmd", Decimal("-0.001")),
        ("source_consumption_count", -1),
        ("source_consumption_total_qte", Decimal("-0.001")),
    ],
)
def test_non_negative_constraints_are_enforced(
    db_session: Session,
    field_name: str,
    invalid_value: Decimal | int,
) -> None:
    article = _create_article(db_session)
    values: dict[str, object] = {
        "id_article": article.id_article,
        "week_start": date(2026, 4, 27),
        "week_end": date(2026, 5, 3),
        "qte_prevue": Decimal("1.000"),
        "model_name": MODEL_NAME,
        "classe": "smooth",
        "history_until_week_end": HISTORY_UNTIL_WEEK_END,
        "source_consumption_count": SOURCE_CONSUMPTION_COUNT,
        "source_consumption_total_qte": SOURCE_CONSUMPTION_TOTAL_QTE,
        "stock_securite": Decimal("1.000"),
        "point_cmd": Decimal("1.000"),
    }
    values[field_name] = invalid_value
    db_session.add(Prevision(**values))

    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_week_end_cannot_precede_week_start(db_session: Session) -> None:
    article = _create_article(db_session)
    db_session.add(
        Prevision(
            id_article=article.id_article,
            week_start=date(2026, 4, 27),
            week_end=date(2026, 4, 26),
            qte_prevue=Decimal("1.000"),
            model_name=MODEL_NAME,
            classe="smooth",
            history_until_week_end=HISTORY_UNTIL_WEEK_END,
            source_consumption_count=SOURCE_CONSUMPTION_COUNT,
            source_consumption_total_qte=SOURCE_CONSUMPTION_TOTAL_QTE,
            stock_securite=Decimal("1.000"),
            point_cmd=Decimal("1.000"),
        )
    )

    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_saving_previsions_does_not_insert_or_modify_historical_consumptions(
    db_session: Session,
) -> None:
    article = _create_article(db_session)
    db_session.add(
        Consommation(
            famille_code=article.famille_code,
            article=article.nomenclature,
            qte=Decimal("10.000"),
            date_consommation=date(2026, 4, 20),
        )
    )
    db_session.flush()
    consumption_count_before = db_session.scalar(
        select(func.count(Consommation.id_consommation))
    )

    _save_forecast(db_session, article)

    assert db_session.scalar(
        select(func.count(Consommation.id_consommation))
    ) == consumption_count_before
    assert db_session.scalar(select(func.count(Prevision.id_prevision))) == STANDARD_FORECAST_WEEKS
