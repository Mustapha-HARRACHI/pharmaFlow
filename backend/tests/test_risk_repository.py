from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Article, ArticleRisk, ArticleRiskLine, Base, Commercial, Consommation, Depot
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


def _risk_row(
    *,
    article_id: int,
    nomenclature: str,
    nearest_expiry_date: date | None,
    shortage_level: str,
    shortage_rank: int,
    coverage_version: str = "v1",
) -> ArticleRisk:
    return ArticleRisk(
        id_article=article_id,
        nomenclature=nomenclature,
        famille_code=900,
        stock_total=Decimal("10.000"),
        prevision_qte=Decimal("5.000"),
        manque_qte=Decimal("0.000"),
        nearest_expiry_date=nearest_expiry_date,
        risk_expiration_percentage=Decimal("0.000"),
        shortage_level=shortage_level,
        shortage_rank=shortage_rank,
        safety_stock=Decimal("1.000"),
        reorder_point=Decimal("2.000"),
        stock_min_trad=Decimal("12.000"),
        stock_max_trad=Decimal("15.000"),
        point_cmd_trad=Decimal("4.000"),
        reference_date=date(2026, 2, 2),
        coverage_version=coverage_version,
    )


def test_normalize_cached_risk_levels_stores_french_labels_and_ranks(
    db_session: Session,
) -> None:
    db_session.add_all(
        [
            _risk_row(
                article_id=1,
                nomenclature="PYTEST RISK CACHE HIGH",
                nearest_expiry_date=date(2026, 6, 30),
                shortage_level="high",
                shortage_rank=0,
            ),
            _risk_row(
                article_id=2,
                nomenclature="PYTEST RISK CACHE UNKNOWN",
                nearest_expiry_date=date(2026, 7, 1),
                shortage_level="unexpected",
                shortage_rank=3,
            ),
        ]
    )
    db_session.commit()

    updated = risk_repository.normalize_cached_risk_levels(db_session)
    db_session.commit()

    rows = {
        row.id_article: row
        for row in db_session.query(ArticleRisk).order_by(ArticleRisk.id_article)
    }
    assert updated == 2
    assert rows[1].shortage_level == "Élevé"
    assert rows[1].shortage_rank == 3
    assert rows[2].shortage_level == "Inconnu"
    assert rows[2].shortage_rank == 0


def test_cached_risks_sort_expiry_then_shortage_for_default_and_date_sort(
    db_session: Session,
) -> None:
    same_date = date(2026, 6, 30)
    later_date = date(2026, 7, 15)
    db_session.add_all(
        [
            _risk_row(
                article_id=1,
                nomenclature="PYTEST RISK SORT LOW",
                nearest_expiry_date=same_date,
                shortage_level="Faible",
                shortage_rank=1,
            ),
            _risk_row(
                article_id=2,
                nomenclature="PYTEST RISK SORT MEDIUM",
                nearest_expiry_date=same_date,
                shortage_level="Moyen",
                shortage_rank=2,
            ),
            _risk_row(
                article_id=3,
                nomenclature="PYTEST RISK SORT HIGH",
                nearest_expiry_date=same_date,
                shortage_level="Élevé",
                shortage_rank=3,
            ),
            _risk_row(
                article_id=4,
                nomenclature="PYTEST RISK SORT LATER",
                nearest_expiry_date=later_date,
                shortage_level="Élevé",
                shortage_rank=3,
            ),
        ]
    )
    db_session.commit()

    default_rows = risk_repository.list_cached_risks(
        db_session,
        article_ids=[1, 2, 3, 4],
        page=1,
        page_size=10,
    )
    date_rows = risk_repository.list_cached_risks(
        db_session,
        article_ids=[1, 2, 3, 4],
        page=1,
        page_size=10,
        sort_by="nearest_expiry_date",
        sort_dir="asc",
    )

    assert [row.id_article for row in default_rows] == [3, 2, 1, 4]
    assert [row.id_article for row in date_rows] == [3, 2, 1, 4]


def test_upsert_cached_risk_stores_direct_traditional_columns(
    db_session: Session,
) -> None:
    item = SimpleNamespace(
        article_id=1,
        nomenclature="PYTEST RISK TRADITIONAL CACHE",
        stock_total=Decimal("10.000"),
        prevision_qte=Decimal("5.000"),
        manque_qte=Decimal("0.000"),
        nearest_expiry_date=date(2026, 6, 30),
        expiry=SimpleNamespace(worst_percent=Decimal("0.000")),
        shortage=SimpleNamespace(level="medium"),
        forecast=SimpleNamespace(
            stock_securite=Decimal("3.000"),
            point_cmd=Decimal("7.000"),
        ),
        traditional=SimpleNamespace(
            stock_min_trad=Decimal("12.000"),
            stock_max_trad=Decimal("15.000"),
            point_cmd_trad=Decimal("4.000"),
        ),
        commercial_lines=[
            SimpleNamespace(
                idarticulo=8800010,
                articulo="PYTEST RISK TRADITIONAL COMMERCIAL",
                lot="LOT-A",
                depot_label="CENTRAL",
                stock_initial=Decimal("10.000"),
                expiry_date=date(2026, 6, 30),
                remaining_at_expiry=Decimal("5.000"),
                prevision_qte=Decimal("5.000"),
                demand_until_expiry_qte=Decimal("5.000"),
                interval_forecast_qte=Decimal("5.000"),
                incoming_deficit_qte=Decimal("0.000"),
                effective_stock_qte=Decimal("10.000"),
                balance_qte=Decimal("5.000"),
                manque_qte=Decimal("0.000"),
                rupture_level="low",
                shortage_level="Faible",
                expiry_risk_score=Decimal("0.500000"),
                expiry_risk_percent=Decimal("50.000"),
                calculation_status="forecast",
            )
        ],
    )

    row = risk_repository.upsert_cached_risk(
        db_session,
        item=item,
        famille_code=900,
        reference_date=date(2026, 2, 2),
        coverage_version="v1",
    )

    assert row.shortage_level == "Moyen"
    assert row.shortage_rank == 2
    assert row.stock_min_trad == Decimal("12.000")
    assert row.stock_max_trad == Decimal("15.000")
    assert row.point_cmd_trad == Decimal("4.000")
    assert len(row.commercial_lines) == 1
    assert row.commercial_lines[0].nom_commercial == "PYTEST RISK TRADITIONAL COMMERCIAL"
    assert row.commercial_lines[0].shortage_level == "Faible"
    assert row.commercial_lines[0].shortage_rank == 1


def test_upsert_cached_risk_allows_missing_traditional_values(
    db_session: Session,
) -> None:
    item = SimpleNamespace(
        article_id=2,
        nomenclature="PYTEST RISK NO TRADITIONAL CACHE",
        stock_total=Decimal("10.000"),
        prevision_qte=Decimal("5.000"),
        manque_qte=Decimal("0.000"),
        nearest_expiry_date=None,
        expiry=SimpleNamespace(worst_percent=None),
        shortage=SimpleNamespace(level="low"),
        forecast=SimpleNamespace(
            stock_securite=Decimal("3.000"),
            point_cmd=Decimal("7.000"),
        ),
        commercial_lines=[],
    )

    row = risk_repository.upsert_cached_risk(
        db_session,
        item=item,
        famille_code=900,
        reference_date=date(2026, 2, 2),
        coverage_version="v1",
    )

    assert row.stock_min_trad is None
    assert row.stock_max_trad is None
    assert row.point_cmd_trad is None


def test_cached_risk_line_completeness_detects_missing_detail_rows(
    db_session: Session,
) -> None:
    article = _create_article(
        db_session,
        nomenclature="PYTEST RISK LINE COMPLETENESS",
        dci="PYTEST RISK LINE COMPLETENESS DCI",
    )
    depot = Depot(code_depot=8_800_101, depot="PYTEST RISK LINE DEPOT")
    db_session.add(depot)
    db_session.add(
        Commercial(
            idarticulo=8_800_102,
            articulo="PYTEST RISK LINE DETAIL",
            stock=10,
            prix=Decimal("1.0000"),
            lot="LOT-LINE",
            date_peremption=date(2026, 7, 1),
            code_depot=depot.code_depot,
            id_article=article.id_article,
        )
    )
    risk = _risk_row(
        article_id=article.id_article,
        nomenclature=article.nomenclature,
        nearest_expiry_date=date(2026, 7, 1),
        shortage_level="Faible",
        shortage_rank=1,
    )
    db_session.add(risk)
    db_session.commit()

    assert risk_repository.get_cached_risk_line_complete_article_ids(
        db_session,
        [article.id_article],
    ) == set()

    db_session.add(
        ArticleRiskLine(
            article_risk_id=risk.id,
            id_article=article.id_article,
            idarticulo=8_800_102,
            nom_commercial="PYTEST RISK LINE DETAIL",
            stock=Decimal("10.000"),
            calculation_status="forecast",
            fefo_rank=1,
        )
    )
    db_session.commit()

    assert risk_repository.get_cached_risk_line_complete_article_ids(
        db_session,
        [article.id_article],
    ) == {article.id_article}
