from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Article, Base, Commercial, Consommation, Depot
from app.repositories import dashboard_repository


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


def _add_article(
    db: Session,
    *,
    nomenclature: str,
    famille_code: int = 900,
) -> Article:
    article = Article(
        dci=f"{nomenclature} DCI",
        nomenclature=nomenclature,
        famille_code=famille_code,
        chaine_froid=False,
        active=True,
    )
    db.add(article)
    db.flush()
    return article


def _add_depot(db: Session, code: int, name: str) -> Depot:
    depot = Depot(code_depot=code, depot=name)
    db.add(depot)
    db.flush()
    return depot


def _add_commercial(
    db: Session,
    *,
    line_id: int,
    article: Article | None,
    depot: Depot,
    stock: int,
    price: str,
    expiry_date: date | None = None,
) -> Commercial:
    commercial = Commercial(
        idarticulo=line_id,
        articulo=f"COMMERCIAL {line_id}",
        stock=stock,
        prix=Decimal(price),
        lot=f"LOT-{line_id}",
        date_peremption=expiry_date,
        code_depot=depot.code_depot,
        id_article=article.id_article if article is not None else None,
    )
    db.add(commercial)
    return commercial


def test_reference_date_uses_latest_consumption_date(
    db_session: Session,
) -> None:
    db_session.add_all(
        [
            Consommation(
                famille_code=900,
                article="REFERENCE ARTICLE",
                qte=Decimal("1"),
                date_consommation=date(2026, 4, 1),
            ),
            Consommation(
                famille_code=900,
                article="REFERENCE ARTICLE",
                qte=Decimal("2"),
                date_consommation=date(2026, 4, 29),
            ),
        ]
    )
    db_session.commit()

    assert dashboard_repository.get_reference_date(db_session) == date(
        2026,
        4,
        29,
    )


def test_inventory_counts_stock_and_value(
    db_session: Session,
) -> None:
    depot = _add_depot(db_session, 1, "CENTRAL")
    family_900 = _add_article(
        db_session,
        nomenclature="INVENTORY FAMILY 900",
    )
    _add_article(
        db_session,
        nomenclature="INVENTORY FAMILY 901",
        famille_code=901,
    )
    _add_commercial(
        db_session,
        line_id=1,
        article=family_900,
        depot=depot,
        stock=10,
        price="2.5000",
    )
    _add_commercial(
        db_session,
        line_id=2,
        article=None,
        depot=depot,
        stock=5,
        price="4.0000",
    )
    db_session.commit()

    aggregate = dashboard_repository.get_inventory_aggregate(db_session)

    assert aggregate.total_articles == 2
    assert aggregate.family_900_articles == 1
    assert aggregate.commercial_lines == 2
    assert aggregate.unlinked_commercial_lines == 1
    assert aggregate.stock_total == Decimal("15")
    assert aggregate.stock_value_total == Decimal("45.0000")


def test_consumption_totals_and_monthly_aggregation(
    db_session: Session,
) -> None:
    depot = _add_depot(db_session, 1, "CONSUMPTION DEPOT")
    article = _add_article(db_session, nomenclature="CONSUMPTION ARTICLE")
    _add_commercial(
        db_session,
        line_id=1,
        article=article,
        depot=depot,
        stock=10,
        price="2.0000",
    )
    reference_date = date(2026, 4, 29)
    period_start = date(2025, 5, 1)
    db_session.add_all(
        [
            Consommation(
                famille_code=900,
                article="CONSUMPTION ARTICLE",
                qte=Decimal("10"),
                date_consommation=period_start - timedelta(days=1),
            ),
            Consommation(
                famille_code=900,
                article="CONSUMPTION ARTICLE",
                qte=Decimal("20"),
                date_consommation=period_start,
            ),
            Consommation(
                famille_code=900,
                article="CONSUMPTION ARTICLE",
                qte=Decimal("30"),
                date_consommation=date(2026, 4, 1),
            ),
            Consommation(
                famille_code=900,
                article="CONSUMPTION ARTICLE",
                qte=Decimal("40"),
                date_consommation=reference_date,
            ),
        ]
    )
    db_session.commit()

    aggregate = dashboard_repository.get_consumption_aggregate(
        db_session,
        reference_date=reference_date,
        period_start=period_start,
    )
    monthly = dashboard_repository.list_monthly_consumption(
        db_session,
        reference_date=reference_date,
        period_start=period_start,
    )
    monthly_values = dashboard_repository.list_monthly_consumption_values(
        db_session,
        reference_date=reference_date,
    )

    assert aggregate.total_quantity == Decimal("100.000")
    assert aggregate.last_12_months_quantity == Decimal("90.000")
    assert aggregate.historical_value == Decimal("200.0000000000")
    assert len(monthly) == 12
    assert monthly[0] == dashboard_repository.MonthlyConsumptionRow(
        month="2025-05",
        quantity=Decimal("20.000"),
    )
    assert monthly[-1] == dashboard_repository.MonthlyConsumptionRow(
        month="2026-04",
        quantity=Decimal("70.000"),
    )
    assert sum(
        (row.quantity for row in monthly),
        Decimal("0"),
    ) == aggregate.last_12_months_quantity
    assert sum(
        (row.value for row in monthly_values),
        Decimal("0"),
    ) == aggregate.historical_value


def test_expiry_horizon_buckets_count_commercial_lines(
    db_session: Session,
) -> None:
    reference_date = date(2026, 4, 29)
    depot = _add_depot(db_session, 2, "EXPIRY DEPOT")
    article = _add_article(db_session, nomenclature="EXPIRY ARTICLE")
    expiry_dates = [
        reference_date,
        reference_date + timedelta(days=10),
        reference_date + timedelta(days=60),
        reference_date + timedelta(days=120),
        None,
    ]
    for index, expiry_date in enumerate(expiry_dates, start=10):
        _add_commercial(
            db_session,
            line_id=index,
            article=article,
            depot=depot,
            stock=1,
            price="1",
            expiry_date=expiry_date,
        )
    db_session.commit()

    aggregate = dashboard_repository.get_expiry_horizon_aggregate(
        db_session,
        reference_date=reference_date,
        thirty_day_date=reference_date + timedelta(days=30),
        ninety_day_date=reference_date + timedelta(days=90),
    )

    assert aggregate.expired_or_due == 1
    assert aggregate.less_30_days == 1
    assert aggregate.between_30_90_days == 1
    assert aggregate.more_90_days == 1
    assert aggregate.missing_expiry == 1


def test_top_stock_value_is_bounded_and_sorted(
    db_session: Session,
) -> None:
    depot = _add_depot(db_session, 3, "VALUE DEPOT")
    articles = [
        _add_article(db_session, nomenclature=f"VALUE ARTICLE {index}")
        for index in range(12)
    ]
    for index, article in enumerate(articles, start=1):
        _add_commercial(
            db_session,
            line_id=100 + index,
            article=article,
            depot=depot,
            stock=index,
            price="10",
        )
    db_session.commit()

    rows = dashboard_repository.list_top_stock_value(
        db_session,
        limit=10,
    )

    assert len(rows) == 10
    assert rows[0].nomenclature == "VALUE ARTICLE 11"
    assert rows[0].stock_value == Decimal("120.0000")
    assert rows[-1].nomenclature == "VALUE ARTICLE 2"


def test_demand_states_use_positive_week_forecastability_inputs(
    db_session: Session,
) -> None:
    forecastable = _add_article(
        db_session,
        nomenclature="DEMAND FORECASTABLE",
    )
    insufficient = _add_article(
        db_session,
        nomenclature="DEMAND INSUFFICIENT",
    )
    no_history = _add_article(
        db_session,
        nomenclature="DEMAND NO HISTORY",
    )
    db_session.add_all(
        [
            Consommation(
                famille_code=900,
                article=forecastable.nomenclature,
                qte=Decimal("1"),
                date_consommation=date(2026, 1, 5) + timedelta(weeks=week),
            )
            for week in range(5)
        ]
        + [
            Consommation(
                famille_code=900,
                article=insufficient.nomenclature,
                qte=Decimal("1"),
                date_consommation=date(2026, 1, 5) + timedelta(weeks=week),
            )
            for week in range(4)
        ]
    )
    db_session.commit()

    states = {
        state.article_id: state
        for state in dashboard_repository.list_family_900_demand_states(
            db_session
        )
    }

    assert states[forecastable.id_article].positive_weeks == 5
    assert states[forecastable.id_article].consumption_count == 5
    assert states[insufficient.id_article].positive_weeks == 4
    assert states[no_history.id_article].positive_weeks == 0
    assert states[no_history.id_article].consumption_count == 0


def test_no_consumption_returns_safe_values(
    db_session: Session,
) -> None:
    assert dashboard_repository.get_reference_date(db_session) is None

    aggregate = dashboard_repository.get_consumption_aggregate(
        db_session,
        reference_date=None,
        period_start=None,
    )
    monthly = dashboard_repository.list_monthly_consumption(
        db_session,
        reference_date=None,
        period_start=None,
    )

    assert aggregate.total_quantity == Decimal("0")
    assert aggregate.last_12_months_quantity == Decimal("0")
    assert aggregate.historical_value == Decimal("0")
    assert monthly == []
