from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Generator

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Article, Base, Commercial, Consommation, Depot
from app.repositories.article_repository import (
    count_articles,
    get_article_consumption_totals,
    get_article_by_id,
    get_article_commercial_aggregates,
    get_commercial_for_article,
    get_article_stats,
    get_family_counts,
    get_family_label,
    list_articles_base,
    list_commercials_for_article,
    list_depots,
    update_article_flags,
)


PYTEST_DEPOT_CODE = 9_876_543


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
    dci: str,
    nomenclature: str,
    famille_code: int = 900,
    chaine_froid: bool = False,
    active: bool = True,
) -> Article:
    article = Article(
        dci=dci,
        nomenclature=nomenclature,
        famille_code=famille_code,
        chaine_froid=chaine_froid,
        active=active,
    )
    db.add(article)
    db.flush()
    return article


def _ensure_depot(db: Session) -> Depot:
    depot = db.scalar(select(Depot).where(Depot.code_depot == PYTEST_DEPOT_CODE))
    if depot is not None:
        return depot

    depot = Depot(code_depot=PYTEST_DEPOT_CODE, depot="PYTEST-REPO DEPOT")
    db.add(depot)
    db.flush()
    return depot


def _create_commercial(
    db: Session,
    *,
    idarticulo: int,
    article: Article,
    stock: int,
    prix: str,
) -> Commercial:
    _ensure_depot(db)
    commercial = Commercial(
        idarticulo=idarticulo,
        articulo=f"PYTEST-REPO COMMERCIAL {idarticulo}",
        stock=stock,
        prix=Decimal(prix),
        code_depot=PYTEST_DEPOT_CODE,
        id_article=article.id_article,
    )
    db.add(commercial)
    db.flush()
    return commercial


def _create_consumption(
    db: Session,
    *,
    article: Article,
    qte: str,
    famille_code: int | None = None,
    article_name: str | None = None,
) -> Consommation:
    consommation = Consommation(
        famille_code=article.famille_code if famille_code is None else famille_code,
        article=article.nomenclature if article_name is None else article_name,
        qte=Decimal(qte),
        date_consommation=date(2026, 1, 1),
    )
    db.add(consommation)
    db.flush()
    return consommation


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.0001"))


def test_get_family_label_known_code_and_unknown_fallback() -> None:
    assert get_family_label(900) == "F-MEDICAMENTS"
    assert get_family_label(999) == "Famille 999"


def test_list_articles_base_returns_active_articles_before_inactive(db_session: Session) -> None:
    inactive = _create_article(
        db_session,
        dci="PYTEST-REPO ORDER INACTIVE",
        nomenclature="PYTEST-REPO ORDER AAA INACTIVE",
        active=False,
    )
    active = _create_article(
        db_session,
        dci="PYTEST-REPO ORDER ACTIVE",
        nomenclature="PYTEST-REPO ORDER ZZZ ACTIVE",
        active=True,
    )
    db_session.commit()

    rows = list_articles_base(db_session, search="PYTEST-REPO ORDER", page=1, page_size=10)

    assert [row.id_article for row in rows] == [active.id_article, inactive.id_article]


def test_list_articles_base_filters_by_nomenclature_search_only(db_session: Session) -> None:
    visible = _create_article(
        db_session,
        dci="PYTEST-REPO SEARCH DCI",
        nomenclature="PYTEST-REPO VISIBLEONLY ARTICLE",
    )
    _create_article(
        db_session,
        dci="PYTEST-REPO VISIBLEONLY DCI",
        nomenclature="PYTEST-REPO HIDDEN ARTICLE",
    )
    db_session.commit()

    rows = list_articles_base(db_session, search="VISIBLEONLY", page=1, page_size=10)

    assert [row.id_article for row in rows] == [visible.id_article]


def test_list_articles_base_filters_by_famille_code(db_session: Session) -> None:
    expected = _create_article(
        db_session,
        dci="PYTEST-REPO FAMILY MED",
        nomenclature="PYTEST-REPO FAMILY COMMON MED",
        famille_code=900,
    )
    _create_article(
        db_session,
        dci="PYTEST-REPO FAMILY LAIT",
        nomenclature="PYTEST-REPO FAMILY COMMON LAIT",
        famille_code=902,
    )
    db_session.commit()

    rows = list_articles_base(
        db_session,
        search="PYTEST-REPO FAMILY COMMON",
        famille_code=900,
        page=1,
        page_size=10,
    )

    assert [row.id_article for row in rows] == [expected.id_article]


def test_list_and_count_articles_base_filter_by_active_status(db_session: Session) -> None:
    active = _create_article(
        db_session,
        dci="PYTEST-REPO ACTIVE FILTER ACTIVE",
        nomenclature="PYTEST-REPO ACTIVE FILTER ACTIVE",
        active=True,
    )
    inactive = _create_article(
        db_session,
        dci="PYTEST-REPO ACTIVE FILTER INACTIVE",
        nomenclature="PYTEST-REPO ACTIVE FILTER INACTIVE",
        active=False,
    )
    db_session.commit()

    active_rows = list_articles_base(
        db_session,
        search="PYTEST-REPO ACTIVE FILTER",
        active_filter="active",
    )
    inactive_rows = list_articles_base(
        db_session,
        search="PYTEST-REPO ACTIVE FILTER",
        active_filter="inactive",
    )

    assert [row.id_article for row in active_rows] == [active.id_article]
    assert [row.id_article for row in inactive_rows] == [inactive.id_article]
    assert count_articles(
        db_session,
        search="PYTEST-REPO ACTIVE FILTER",
        active_filter="active",
    ) == 1
    assert count_articles(
        db_session,
        search="PYTEST-REPO ACTIVE FILTER",
        active_filter="inactive",
    ) == 1
    assert count_articles(
        db_session,
        search="PYTEST-REPO ACTIVE FILTER",
        active_filter="all",
    ) == 2


def test_get_article_commercial_aggregates_computes_prices_and_stock_value(db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-REPO AGG",
        nomenclature="PYTEST-REPO AGG ARTICLE",
    )
    _ensure_depot(db_session)
    db_session.add_all(
        [
            Commercial(
                idarticulo=9_876_001,
                articulo="PYTEST-REPO AGG COMMERCIAL 1",
                stock=2,
                prix=Decimal("1.2500"),
                code_depot=PYTEST_DEPOT_CODE,
                id_article=article.id_article,
            ),
            Commercial(
                idarticulo=9_876_002,
                articulo="PYTEST-REPO AGG COMMERCIAL 2",
                stock=3,
                prix=Decimal("2.5000"),
                code_depot=PYTEST_DEPOT_CODE,
                id_article=article.id_article,
            ),
            Commercial(
                idarticulo=9_876_003,
                articulo="PYTEST-REPO AGG UNLINKED",
                stock=99,
                prix=Decimal("99.0000"),
                code_depot=PYTEST_DEPOT_CODE,
                id_article=None,
            ),
        ]
    )
    db_session.commit()

    aggregates = get_article_commercial_aggregates(db_session, [article.id_article])

    assert set(aggregates) == {article.id_article}
    assert _decimal(aggregates[article.id_article]["stock_value"]) == Decimal("10.0000")
    assert _decimal(aggregates[article.id_article]["prix_moy"]) == Decimal("1.8750")
    assert _decimal(aggregates[article.id_article]["prix_max"]) == Decimal("2.5000")
    assert get_article_commercial_aggregates(db_session, []) == {}


def test_get_article_consumption_totals_matches_family_code_and_nomenclature(db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-REPO CONSO",
        nomenclature="PYTEST-REPO CONSO ARTICLE",
        famille_code=900,
    )
    other_family = _create_article(
        db_session,
        dci="PYTEST-REPO CONSO OTHER FAMILY",
        nomenclature="PYTEST-REPO CONSO ARTICLE",
        famille_code=901,
    )
    _create_consumption(db_session, article=article, qte="2.5")
    _create_consumption(db_session, article=article, qte="3.5")
    _create_consumption(db_session, article=article, qte="99", famille_code=902)
    _create_consumption(db_session, article=article, qte="99", article_name="PYTEST-REPO CONSO OTHER")
    _create_consumption(db_session, article=other_family, qte="4")
    db_session.commit()

    totals = get_article_consumption_totals(db_session, [article.id_article, other_family.id_article])

    assert _decimal(totals[article.id_article]) == Decimal("6.0000")
    assert _decimal(totals[other_family.id_article]) == Decimal("4.0000")
    assert get_article_consumption_totals(db_session, []) == {}


def test_get_article_stats_returns_counts(db_session: Session) -> None:
    before = get_article_stats(db_session)
    _create_article(
        db_session,
        dci="PYTEST-REPO STATS ACTIVE COLD",
        nomenclature="PYTEST-REPO STATS ACTIVE COLD",
        chaine_froid=True,
        active=True,
    )
    _create_article(
        db_session,
        dci="PYTEST-REPO STATS INACTIVE NONCOLD",
        nomenclature="PYTEST-REPO STATS INACTIVE NONCOLD",
        chaine_froid=False,
        active=False,
    )
    db_session.commit()

    after = get_article_stats(db_session)

    assert after["total"] == before["total"] + 2
    assert after["active_count"] == before["active_count"] + 1
    assert after["inactive_count"] == before["inactive_count"] + 1
    assert after["cold_chain_count"] == before["cold_chain_count"] + 1
    assert after["non_cold_chain_count"] == before["non_cold_chain_count"] + 1


def test_get_family_counts_returns_labels_and_counts(db_session: Session) -> None:
    _create_article(
        db_session,
        dci="PYTEST-REPO FAMILY COUNT ONE",
        nomenclature="PYTEST-REPO FAMILY COUNT ONE",
        famille_code=900,
    )
    _create_article(
        db_session,
        dci="PYTEST-REPO FAMILY COUNT TWO",
        nomenclature="PYTEST-REPO FAMILY COUNT TWO",
        famille_code=900,
    )
    _create_article(
        db_session,
        dci="PYTEST-REPO FAMILY COUNT UNKNOWN",
        nomenclature="PYTEST-REPO FAMILY COUNT UNKNOWN",
        famille_code=999,
    )
    db_session.commit()

    family_rows = get_family_counts(db_session)
    rows_by_code = {row["famille_code"]: row for row in family_rows}

    assert rows_by_code[900]["label"] == "F-MEDICAMENTS"
    assert rows_by_code[900]["count"] >= 2
    assert rows_by_code[999] == {
        "famille_code": 999,
        "label": "Famille 999",
        "count": 1,
    }


def test_update_article_flags_changes_values_without_committing(db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-REPO PATCH",
        nomenclature="PYTEST-REPO PATCH ARTICLE",
        chaine_froid=False,
        active=True,
    )
    db_session.commit()

    updated = update_article_flags(
        db_session,
        id_article=article.id_article,
        chaine_froid=True,
        active=False,
    )

    assert updated is not None
    assert updated.chaine_froid is True
    assert updated.active is False
    assert db_session.get(Article, article.id_article).active is False
    assert update_article_flags(db_session, id_article=0, active=True) is None


def test_get_article_by_id_returns_article_or_none(db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-REPO GET",
        nomenclature="PYTEST-REPO GET ARTICLE",
    )
    db_session.commit()

    assert get_article_by_id(db_session, article.id_article).id_article == article.id_article
    assert get_article_by_id(db_session, 0) is None


def test_commercial_helpers_return_only_linked_lines_and_depots(db_session: Session) -> None:
    first = _create_article(
        db_session,
        dci="PYTEST-REPO COMMERCIAL FIRST",
        nomenclature="PYTEST-REPO COMMERCIAL FIRST",
    )
    second = _create_article(
        db_session,
        dci="PYTEST-REPO COMMERCIAL SECOND",
        nomenclature="PYTEST-REPO COMMERCIAL SECOND",
    )
    _create_commercial(db_session, idarticulo=9_876_801, article=first, stock=1, prix="1.0000")
    _create_commercial(db_session, idarticulo=9_876_802, article=second, stock=1, prix="1.0000")
    db_session.commit()

    assert [row.idarticulo for row in list_commercials_for_article(db_session, first.id_article)] == [9_876_801]
    assert get_commercial_for_article(
        db_session,
        id_article=first.id_article,
        idarticulo=9_876_801,
    ).idarticulo == 9_876_801
    assert get_commercial_for_article(
        db_session,
        id_article=first.id_article,
        idarticulo=9_876_802,
    ) is None
    assert [depot.code_depot for depot in list_depots(db_session)] == [PYTEST_DEPOT_CODE]
