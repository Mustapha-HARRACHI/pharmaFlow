from __future__ import annotations

from decimal import Decimal
from typing import Any, Generator

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Article, AtcCode, Base, Commercial, Depot, Therapy
from app.schemas.articles import ArticlePatch
from app.services.article_service import (
    EMPTY_DISPLAY,
    NO_DCI_DISPLAY_CLASS,
    build_article_list_response,
    calculate_abc_classes,
    derive_atc_and_class,
    patch_article_flags,
)


PYTEST_DEPOT_CODE = 9_887_654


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

    depot = Depot(code_depot=PYTEST_DEPOT_CODE, depot="PYTEST-SERVICE DEPOT")
    db.add(depot)
    db.flush()
    return depot


def _add_commercial(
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
        articulo=f"PYTEST-SERVICE COMMERCIAL {idarticulo}",
        stock=stock,
        prix=Decimal(prix),
        code_depot=PYTEST_DEPOT_CODE,
        id_article=article.id_article,
    )
    db.add(commercial)
    db.flush()
    return commercial


def _add_therapy_and_atc(
    db: Session,
    *,
    niveau_2: str = "N02",
    classe: str = "Analgésiques",
    atc: str = "N02BE01",
    dci: str = "PARACETAMOL",
) -> AtcCode:
    therapy = db.get(Therapy, niveau_2)
    if therapy is None:
        therapy = Therapy(niveau_2=niveau_2, classe=classe)
        db.add(therapy)
        db.flush()
    atc_code = AtcCode(atc=atc, dci=dci, niveau_2=niveau_2)
    db.add(atc_code)
    db.flush()
    return atc_code


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.0001"))


def test_pas_de_dci_returns_device_class() -> None:
    result = derive_atc_and_class("Pas de Dci", [], {})

    assert result == {
        "atc": EMPTY_DISPLAY,
        "niveau_2": None,
        "classe": NO_DCI_DISPLAY_CLASS,
    }


def test_no_atc_match_returns_empty_display() -> None:
    atc_codes = [AtcCode(atc="A10AB01", dci="INSULINE", niveau_2="A10")]

    result = derive_atc_and_class("PARACETAMOL", atc_codes, {"A10": "Antidiabétiques"})

    assert result == {
        "atc": EMPTY_DISPLAY,
        "niveau_2": None,
        "classe": EMPTY_DISPLAY,
    }


def test_dci_match_derives_atc_niveau_2_and_therapy_class() -> None:
    atc_codes = [AtcCode(atc="N02BE01", dci="paracétamol", niveau_2="N02")]

    result = derive_atc_and_class("PARACETAMOL", atc_codes, {"N02": "Analgésiques"})

    assert result == {
        "atc": "N02BE01",
        "niveau_2": "N02",
        "classe": "Analgésiques",
    }


def test_calculate_abc_classes_uses_only_active_articles() -> None:
    result = calculate_abc_classes(
        {
            1: Decimal("100"),
            2: Decimal("30"),
            3: Decimal("10"),
            4: Decimal("1000"),
        },
        active_article_ids=[1, 2, 3],
    )

    assert result == {
        1: "A",
        2: "B",
        3: "C",
    }
    assert 4 not in result


def test_build_article_list_response_sets_inactive_abc_to_empty(db_session: Session) -> None:
    active = _create_article(
        db_session,
        dci="PARACETAMOL",
        nomenclature="PYTEST-SERVICE ACTIVE",
        active=True,
    )
    inactive = _create_article(
        db_session,
        dci="PARACETAMOL",
        nomenclature="PYTEST-SERVICE INACTIVE",
        active=False,
    )
    _add_commercial(db_session, idarticulo=9_887_001, article=active, stock=10, prix="10.0000")
    _add_commercial(db_session, idarticulo=9_887_002, article=inactive, stock=100, prix="10.0000")
    _add_therapy_and_atc(db_session)
    db_session.commit()

    response = build_article_list_response(db_session, search="PYTEST-SERVICE", page=1, page_size=10)

    rows_by_id = {item.id_article: item for item in response.items}
    assert rows_by_id[active.id_article].abc_class in {"A", "B", "C"}
    assert rows_by_id[inactive.id_article].abc_class == EMPTY_DISPLAY


def test_build_article_list_response_returns_target_schema_fields(db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="PARACETAMOL",
        nomenclature="PYTEST-SERVICE TARGET FIELDS",
        famille_code=900,
        chaine_froid=True,
        active=True,
    )
    _add_commercial(db_session, idarticulo=9_887_003, article=article, stock=4, prix="2.5000")
    _add_commercial(db_session, idarticulo=9_887_004, article=article, stock=2, prix="5.0000")
    _add_therapy_and_atc(db_session, classe="Analgésiques")
    db_session.commit()

    response = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE TARGET",
        page=1,
        page_size=20,
    )

    assert response.total == 1
    assert response.page == 1
    assert response.page_size == 20
    assert response.pages == 1
    assert response.stats.total == 1
    assert response.families[0].famille_code == 900
    item = response.items[0]
    assert item.id_article == article.id_article
    assert item.dci == "PARACETAMOL"
    assert item.nomenclature == "PYTEST-SERVICE TARGET FIELDS"
    assert item.famille_code == 900
    assert item.famille_label == "F-MEDICAMENTS"
    assert item.atc == "N02BE01"
    assert item.niveau_2 == "N02"
    assert item.classe == "Analgésiques"
    assert item.abc_class in {"A", "B", "C"}
    assert _decimal(item.stock_value) == Decimal("20.0000")
    assert _decimal(item.prix_moy) == Decimal("3.7500")
    assert _decimal(item.prix_max) == Decimal("5.0000")
    assert item.chaine_froid is True
    assert item.active is True


def test_build_article_list_response_computes_pagination_pages(db_session: Session) -> None:
    for index in range(3):
        _create_article(
            db_session,
            dci=f"PYTEST-SERVICE PAGE {index}",
            nomenclature=f"PYTEST-SERVICE PAGE {index}",
        )
    db_session.commit()

    response = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE PAGE",
        page=1,
        page_size=2,
    )

    assert response.total == 3
    assert len(response.items) == 2
    assert response.pages == 2


def test_patch_article_flags_updates_and_returns_item_or_none(db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="Pas de Dci",
        nomenclature="PYTEST-SERVICE PATCH",
        chaine_froid=False,
        active=True,
    )
    _add_commercial(db_session, idarticulo=9_887_005, article=article, stock=1, prix="3.0000")
    db_session.commit()

    item = patch_article_flags(
        db_session,
        id_article=article.id_article,
        patch=ArticlePatch(chaine_froid=True, active=False),
    )

    assert item is not None
    assert item.id_article == article.id_article
    assert item.chaine_froid is True
    assert item.active is False
    assert item.abc_class == EMPTY_DISPLAY
    assert item.atc == EMPTY_DISPLAY
    assert item.classe == NO_DCI_DISPLAY_CLASS
    assert db_session.get(Article, article.id_article).active is False
    assert patch_article_flags(
        db_session,
        id_article=0,
        patch=ArticlePatch(active=True),
    ) is None
