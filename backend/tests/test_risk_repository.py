from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Article, Base, Commercial, Consommation, Depot
from app.repositories import risk_repository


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


def _create_article(
    db: Session,
    *,
    nomenclature: str,
    dci: str,
    famille_code: int = 900,
    positive_weeks: int = 5,
) -> Article:
    article = Article(
        dci=dci,
        nomenclature=nomenclature,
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
                article=nomenclature,
                qte=Decimal("10.000"),
                date_consommation=date(2026, 1, 5) + timedelta(weeks=week),
            )
            for week in range(positive_weeks)
        ]
    )
    db.flush()
    return article


def test_get_data_reference_date_returns_latest_consumption(
    db_session: Session,
) -> None:
    article = _create_article(
        db_session,
        nomenclature="PYTEST RISK REFERENCE",
        dci="PYTEST RISK REFERENCE DCI",
    )
    db_session.add(
        Consommation(
            famille_code=article.famille_code,
            article=article.nomenclature,
            qte=Decimal("1.000"),
            date_consommation=date(2026, 4, 29),
        )
    )
    db_session.commit()

    assert risk_repository.get_data_reference_date(db_session) == date(2026, 4, 29)


def test_family_900_candidates_are_eligible_stable_and_paginated(
    db_session: Session,
) -> None:
    beta = _create_article(
        db_session,
        nomenclature="PYTEST RISK BETA",
        dci="BETA DCI",
    )
    alpha = _create_article(
        db_session,
        nomenclature="PYTEST RISK ALPHA",
        dci="ALPHA DCI",
    )
    _create_article(
        db_session,
        nomenclature="PYTEST RISK INELIGIBLE",
        dci="INELIGIBLE DCI",
        positive_weeks=4,
    )
    _create_article(
        db_session,
        nomenclature="PYTEST RISK NON900",
        dci="NON900 DCI",
        famille_code=901,
    )
    db_session.commit()

    first_page = risk_repository.list_family_900_article_candidates(
        db_session,
        page=1,
        page_size=1,
        search="PYTEST RISK",
    )
    second_page = risk_repository.list_family_900_article_candidates(
        db_session,
        page=2,
        page_size=1,
        search="PYTEST RISK",
    )

    assert risk_repository.count_family_900_article_candidates(
        db_session,
        search="PYTEST RISK",
    ) == 2
    assert [row.id_article for row in first_page] == [alpha.id_article]
    assert [row.id_article for row in second_page] == [beta.id_article]


def test_candidate_search_matches_only_nomenclature(db_session: Session) -> None:
    by_name = _create_article(
        db_session,
        nomenclature="PYTEST RISK SEARCH NAME TOKEN",
        dci="UNRELATED DCI",
    )
    by_dci = _create_article(
        db_session,
        nomenclature="PYTEST RISK SEARCH OTHER",
        dci="SPECIAL DCI TOKEN",
    )
    db_session.commit()

    name_rows = risk_repository.list_family_900_article_candidates(
        db_session,
        page=1,
        page_size=10,
        search="NAME TOKEN",
    )
    dci_rows = risk_repository.list_family_900_article_candidates(
        db_session,
        page=1,
        page_size=10,
        search="SPECIAL DCI",
    )

    assert [row.id_article for row in name_rows] == [by_name.id_article]
    assert dci_rows == []


def test_commercial_lines_are_bulk_loaded_with_depot_labels(
    db_session: Session,
) -> None:
    article = _create_article(
        db_session,
        nomenclature="PYTEST RISK COMMERCIALS",
        dci="PYTEST RISK COMMERCIALS DCI",
    )
    depot = Depot(code_depot=8_800_001, depot="PYTEST RISK CENTRAL")
    db_session.add(depot)
    db_session.flush()
    db_session.add_all(
        [
            Commercial(
                idarticulo=8_800_011,
                articulo="PYTEST RISK COMMERCIAL B",
                stock=20,
                prix=Decimal("1.0000"),
                lot="LOT-B",
                date_peremption=date(2027, 2, 1),
                code_depot=depot.code_depot,
                id_article=article.id_article,
            ),
            Commercial(
                idarticulo=8_800_010,
                articulo="PYTEST RISK COMMERCIAL A",
                stock=10,
                prix=Decimal("1.0000"),
                lot="LOT-A",
                date_peremption=date(2027, 1, 1),
                code_depot=depot.code_depot,
                id_article=article.id_article,
            ),
        ]
    )
    db_session.commit()

    result = risk_repository.get_commercial_lines_for_articles(
        db_session,
        [article.id_article],
    )

    assert [line.idarticulo for line in result[article.id_article]] == [
        8_800_010,
        8_800_011,
    ]
    assert result[article.id_article][0].depot_label == "PYTEST RISK CENTRAL"


def test_consumption_rows_include_full_history_through_reference_date(
    db_session: Session,
) -> None:
    article = Article(
        dci="PYTEST RISK WINDOWS DCI",
        nomenclature="PYTEST RISK WINDOWS",
        famille_code=900,
        chaine_froid=False,
        active=True,
    )
    db_session.add(article)
    db_session.flush()
    reference_date = date(2026, 4, 29)
    db_session.add_all(
        [
            Consommation(
                famille_code=900,
                article=article.nomenclature,
                qte=Decimal("1.000"),
                date_consommation=date(2025, 1, 29),
            ),
            Consommation(
                famille_code=900,
                article=article.nomenclature,
                qte=Decimal("2.000"),
                date_consommation=date(2025, 1, 30),
            ),
            Consommation(
                famille_code=900,
                article=article.nomenclature,
                qte=Decimal("3.000"),
                date_consommation=reference_date,
            ),
            Consommation(
                famille_code=900,
                article=article.nomenclature,
                qte=Decimal("4.000"),
                date_consommation=reference_date + timedelta(days=1),
            ),
        ]
    )
    db_session.commit()

    result = risk_repository.get_consumptions_for_articles(
        db_session,
        [article],
        reference_date=reference_date,
    )

    assert [
        row.date_consommation for row in result[article.id_article]
    ] == [
        date(2025, 1, 29),
        date(2025, 1, 30),
        reference_date,
    ]
