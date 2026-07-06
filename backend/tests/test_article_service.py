from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Generator

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Article, AtcCode, Base, Commercial, Consommation, Depot, Therapy
from app.schemas.articles import ArticlePatch
from app.services.article_service import (
    EMPTY_DISPLAY,
    NO_DCI_DISPLAY_CLASS,
    abc_sort_rank,
    article_repository,
    build_article_list_response,
    calculate_abc_classes,
    derive_atc_and_class,
    normalize_article_dci,
    normalize_article_nomenclature,
    patch_article_flags,
    price_sort_key,
)
from app.services import article_classification_service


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


def _add_consumption(
    db: Session,
    *,
    article: Article,
    qte: str,
) -> Consommation:
    consommation = Consommation(
        famille_code=article.famille_code,
        article=article.nomenclature,
        qte=Decimal(qte),
        date_consommation=date(2026, 1, 1),
    )
    db.add(consommation)
    db.flush()
    return consommation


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


def test_article_create_edit_normalizers() -> None:
    assert normalize_article_dci(None) == "Pas de Dci"
    assert normalize_article_dci(" PAS DE DCI ") == "Pas de Dci"
    assert normalize_article_dci("  PARACETAMOL  ") == "paracetamol"
    assert normalize_article_nomenclature("  rouleau   sterilisation  ") == "ROULEAU STERILISATION"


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


def test_calculate_abc_classes_uses_consumption_values_and_only_active_articles() -> None:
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


def test_calculate_abc_classes_handles_thresholds_zero_values_and_empty_total() -> None:
    result = calculate_abc_classes(
        {
            1: Decimal("80"),
            2: Decimal("15"),
            3: Decimal("5"),
            4: Decimal("0"),
        },
        active_article_ids=[1, 2, 3, 4],
    )

    assert result == {
        1: "A",
        2: "B",
        3: "C",
        4: "C",
    }
    assert calculate_abc_classes({1: Decimal("0"), 2: Decimal("0")}, [1, 2]) == {
        1: EMPTY_DISPLAY,
        2: EMPTY_DISPLAY,
    }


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
    _add_consumption(db_session, article=active, qte="10")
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
    _add_consumption(db_session, article=article, qte="5")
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
    assert item.image_path is None
    assert item.atc == "N02BE01"
    assert item.niveau_2 == "N02"
    assert item.classe == "Analgésiques"
    assert item.abc_class in {"A", "B", "C"}
    assert _decimal(item.stock_value) == Decimal("20.0000")
    assert _decimal(item.prix_moy) == Decimal("3.7500")
    assert _decimal(item.prix_max) == Decimal("5.0000")
    assert item.chaine_froid is True
    assert item.active is True


def test_enrich_article_persists_atc_therapy_and_abc(db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="PARACETAMOL",
        nomenclature="PYTEST-SERVICE CLASSIFY",
    )
    _add_commercial(db_session, idarticulo=9_887_021, article=article, stock=5, prix="4.0000")
    _add_consumption(db_session, article=article, qte="10")
    _add_therapy_and_atc(db_session, classe="Analgésiques")
    db_session.commit()

    article_classification_service.enrich_article(db_session, article)
    db_session.commit()
    db_session.refresh(article)

    assert article.atc_code == "N02BE01"
    assert article.therapy_class == "Analgésiques"
    assert article.abc_class in {"A", "B", "C"}
    assert article.classification_updated_at is not None


def test_enrich_article_without_atc_match_keeps_nullable_classification(db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-SERVICE UNKNOWN DCI",
        nomenclature="PYTEST-SERVICE UNKNOWN CLASSIFY",
    )
    _add_therapy_and_atc(db_session, dci="PARACETAMOL")
    db_session.commit()

    article_classification_service.enrich_article(db_session, article)
    db_session.commit()
    db_session.refresh(article)

    assert article.atc_code is None
    assert article.therapy_class is None
    assert article.abc_class is None
    assert article.classification_updated_at is not None


def test_build_article_list_response_filters_from_saved_atc_and_therapy_class(db_session: Session) -> None:
    expected = _create_article(
        db_session,
        dci="PYTEST-SERVICE SAVED FILTER A",
        nomenclature="PYTEST-SERVICE SAVED FILTER A",
    )
    hidden = _create_article(
        db_session,
        dci="PYTEST-SERVICE SAVED FILTER B",
        nomenclature="PYTEST-SERVICE SAVED FILTER B",
    )
    expected.atc_code = "N02BE01"
    expected.therapy_class = "Analgésiques"
    expected.classification_updated_at = datetime.now(timezone.utc)
    hidden.atc_code = "J01CA04"
    hidden.therapy_class = "Antibactériens"
    hidden.classification_updated_at = datetime.now(timezone.utc)
    db_session.commit()

    response = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE SAVED FILTER",
        atc="n02",
        classe="analgesiques",
    )

    assert response.total == 1
    assert [item.id_article for item in response.items] == [expected.id_article]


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


def test_build_article_list_response_filters_by_active_status(db_session: Session) -> None:
    active = _create_article(
        db_session,
        dci="PYTEST-SERVICE FILTER ACTIVE",
        nomenclature="PYTEST-SERVICE FILTER ACTIVE",
        active=True,
    )
    inactive = _create_article(
        db_session,
        dci="PYTEST-SERVICE FILTER INACTIVE",
        nomenclature="PYTEST-SERVICE FILTER INACTIVE",
        active=False,
    )
    db_session.commit()

    active_response = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE FILTER",
        active_filter="active",
    )
    inactive_response = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE FILTER",
        active_filter="inactive",
    )
    all_response = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE FILTER",
        active_filter="all",
    )

    assert [item.id_article for item in active_response.items] == [active.id_article]
    assert [item.id_article for item in inactive_response.items] == [inactive.id_article]
    assert [item.id_article for item in all_response.items] == [active.id_article, inactive.id_article]


def test_build_article_list_response_filters_by_cold_chain(db_session: Session) -> None:
    cold = _create_article(
        db_session,
        dci="PYTEST-SERVICE COLD TRUE",
        nomenclature="PYTEST-SERVICE COLD TRUE",
        chaine_froid=True,
    )
    non_cold = _create_article(
        db_session,
        dci="PYTEST-SERVICE COLD FALSE",
        nomenclature="PYTEST-SERVICE COLD FALSE",
        chaine_froid=False,
    )
    db_session.commit()

    cold_response = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE COLD",
        chaine_froid=True,
    )
    non_cold_response = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE COLD",
        chaine_froid=False,
    )

    assert [item.id_article for item in cold_response.items] == [cold.id_article]
    assert [item.id_article for item in non_cold_response.items] == [non_cold.id_article]


def test_build_article_list_response_sorts_by_family_code(db_session: Session) -> None:
    family_902 = _create_article(
        db_session,
        dci="PYTEST-SERVICE FAMILY SORT 902",
        nomenclature="PYTEST-SERVICE FAMILY SORT 902",
        famille_code=902,
    )
    family_900 = _create_article(
        db_session,
        dci="PYTEST-SERVICE FAMILY SORT 900",
        nomenclature="PYTEST-SERVICE FAMILY SORT 900",
        famille_code=900,
    )
    db_session.commit()

    asc_response = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE FAMILY SORT",
        sort_by="famille_code",
        sort_order="asc",
    )
    desc_response = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE FAMILY SORT",
        sort_by="famille_code",
        sort_order="desc",
    )

    assert [item.id_article for item in asc_response.items] == [family_900.id_article, family_902.id_article]
    assert [item.id_article for item in desc_response.items] == [family_902.id_article, family_900.id_article]


def test_build_article_list_response_filters_by_atc_and_class_before_pagination(db_session: Session) -> None:
    expected = _create_article(
        db_session,
        dci="PARACETAMOL",
        nomenclature="PYTEST-SERVICE ATC MATCH",
    )
    _create_article(
        db_session,
        dci="AMOXICILLINE",
        nomenclature="PYTEST-SERVICE ATC HIDDEN",
    )
    _add_therapy_and_atc(
        db_session,
        niveau_2="N02",
        classe="Analgésiques",
        atc="N02BE01",
        dci="PARACETAMOL",
    )
    _add_therapy_and_atc(
        db_session,
        niveau_2="J01",
        classe="Antibactériens",
        atc="J01CA04",
        dci="AMOXICILLINE",
    )
    db_session.commit()

    response = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE ATC",
        atc="N02",
        classe="analgesiques",
        page=1,
        page_size=1,
    )

    assert response.total == 1
    assert response.pages == 1
    assert [item.id_article for item in response.items] == [expected.id_article]
    assert response.items[0].atc == "N02BE01"
    assert response.items[0].classe == "Analgésiques"


def test_build_article_list_response_filters_by_empty_display_class(db_session: Session) -> None:
    expected = _create_article(
        db_session,
        dci="PYTEST-SERVICE NO ATC MATCH",
        nomenclature="PYTEST-SERVICE EMPTY CLASS MATCH",
    )
    _create_article(
        db_session,
        dci="PARACETAMOL",
        nomenclature="PYTEST-SERVICE EMPTY CLASS HIDDEN",
    )
    _add_therapy_and_atc(
        db_session,
        niveau_2="N02",
        classe="Analgésiques",
        atc="N02BE01",
        dci="PARACETAMOL",
    )
    db_session.commit()

    response = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE EMPTY CLASS",
        classe="—",
    )

    assert response.total == 1
    assert [item.id_article for item in response.items] == [expected.id_article]
    assert response.items[0].classe == EMPTY_DISPLAY


def test_build_article_list_response_sorts_abc_with_empty_last(db_session: Session) -> None:
    first = _create_article(db_session, dci="PYTEST-SERVICE ABC 1", nomenclature="PYTEST-SERVICE ABC 1")
    second = _create_article(db_session, dci="PYTEST-SERVICE ABC 2", nomenclature="PYTEST-SERVICE ABC 2")
    third = _create_article(db_session, dci="PYTEST-SERVICE ABC 3", nomenclature="PYTEST-SERVICE ABC 3")
    inactive = _create_article(
        db_session,
        dci="PYTEST-SERVICE ABC INACTIVE",
        nomenclature="PYTEST-SERVICE ABC INACTIVE",
        active=False,
    )
    _add_commercial(db_session, idarticulo=9_887_101, article=first, stock=70, prix="1.0000")
    _add_commercial(db_session, idarticulo=9_887_102, article=second, stock=20, prix="1.0000")
    _add_commercial(db_session, idarticulo=9_887_103, article=third, stock=10, prix="1.0000")
    _add_commercial(db_session, idarticulo=9_887_104, article=inactive, stock=1000, prix="1.0000")
    _add_consumption(db_session, article=first, qte="70")
    _add_consumption(db_session, article=second, qte="20")
    _add_consumption(db_session, article=third, qte="10")
    _add_consumption(db_session, article=inactive, qte="1000")
    db_session.commit()

    asc = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE ABC",
        sort_by="abc",
        sort_order="asc",
    )
    desc = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE ABC",
        sort_by="abc",
        sort_order="desc",
    )

    assert [item.abc_class for item in asc.items] == ["A", "B", "C", EMPTY_DISPLAY]
    assert [item.id_article for item in asc.items][-1] == inactive.id_article
    assert [item.abc_class for item in desc.items] == ["C", "B", "A", EMPTY_DISPLAY]
    assert [item.id_article for item in desc.items][-1] == inactive.id_article
    assert abc_sort_rank(EMPTY_DISPLAY, "asc") == 99
    assert abc_sort_rank(EMPTY_DISPLAY, "desc") == 99


def test_build_article_list_response_sorts_prices_with_null_last(db_session: Session) -> None:
    low = _create_article(db_session, dci="PYTEST-SERVICE PRICE LOW", nomenclature="PYTEST-SERVICE PRICE LOW")
    high = _create_article(db_session, dci="PYTEST-SERVICE PRICE HIGH", nomenclature="PYTEST-SERVICE PRICE HIGH")
    missing = _create_article(
        db_session,
        dci="PYTEST-SERVICE PRICE MISSING",
        nomenclature="PYTEST-SERVICE PRICE MISSING",
    )
    inactive = _create_article(
        db_session,
        dci="PYTEST-SERVICE PRICE INACTIVE",
        nomenclature="PYTEST-SERVICE PRICE INACTIVE",
        active=False,
    )
    _add_commercial(db_session, idarticulo=9_887_201, article=low, stock=1, prix="1.0000")
    _add_commercial(db_session, idarticulo=9_887_202, article=low, stock=1, prix="3.0000")
    _add_commercial(db_session, idarticulo=9_887_203, article=high, stock=1, prix="9.0000")
    _add_commercial(db_session, idarticulo=9_887_204, article=inactive, stock=1, prix="0.5000")
    db_session.commit()

    asc = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE PRICE",
        sort_by="prix_moy",
        sort_order="asc",
    )
    desc = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE PRICE",
        sort_by="prix_moy",
        sort_order="desc",
    )
    max_desc = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE PRICE",
        sort_by="prix_max",
        sort_order="desc",
    )

    assert [item.id_article for item in asc.items] == [
        low.id_article,
        high.id_article,
        missing.id_article,
        inactive.id_article,
    ]
    assert [item.id_article for item in desc.items] == [
        high.id_article,
        low.id_article,
        missing.id_article,
        inactive.id_article,
    ]
    assert [item.id_article for item in max_desc.items] == [
        high.id_article,
        low.id_article,
        missing.id_article,
        inactive.id_article,
    ]
    assert price_sort_key(None, "asc")[0] == 1
    assert price_sort_key(None, "desc")[0] == 1


def test_build_article_list_response_uses_saved_classification_without_legacy_derivation(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for index in range(10):
        _create_article(
            db_session,
            dci=f"PYTEST-SERVICE PERF DCI {index}",
            nomenclature=f"PYTEST-SERVICE PERF {index:02d}",
        )
    db_session.commit()

    calls: list[str] = []

    def fake_derive(article_dci: str, _atc_codes: list[AtcCode], _therapy_map: dict[str, str]) -> dict[str, str | None]:
        calls.append(article_dci)
        return {
            "atc": EMPTY_DISPLAY,
            "niveau_2": None,
            "classe": EMPTY_DISPLAY,
        }

    monkeypatch.setattr("app.services.article_service.derive_atc_and_class", fake_derive)
    monkeypatch.setattr(article_repository, "list_atc_codes", lambda _db: [])
    monkeypatch.setattr(article_repository, "get_therapy_map", lambda _db: {})

    response = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE PERF",
        page=2,
        page_size=3,
    )

    assert len(response.items) == 3
    assert calls == []


def test_build_article_list_response_does_not_rederive_shared_dci(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for index in range(3):
        _create_article(
            db_session,
            dci="PYTEST-SERVICE SHARED DCI",
            nomenclature=f"PYTEST-SERVICE CACHE {index}",
        )
    db_session.commit()

    calls: list[str] = []

    def fake_derive(article_dci: str, _atc_codes: list[AtcCode], _therapy_map: dict[str, str]) -> dict[str, str | None]:
        calls.append(article_dci)
        return {
            "atc": EMPTY_DISPLAY,
            "niveau_2": None,
            "classe": EMPTY_DISPLAY,
        }

    monkeypatch.setattr("app.services.article_service.derive_atc_and_class", fake_derive)
    monkeypatch.setattr(article_repository, "list_atc_codes", lambda _db: [])
    monkeypatch.setattr(article_repository, "get_therapy_map", lambda _db: {})

    response = build_article_list_response(
        db_session,
        search="PYTEST-SERVICE CACHE",
        page=1,
        page_size=3,
    )

    assert len(response.items) == 3
    assert calls == []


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
    assert item.image_path is None
    assert item.abc_class == EMPTY_DISPLAY
    assert item.atc == EMPTY_DISPLAY
    assert item.classe == NO_DCI_DISPLAY_CLASS
    assert db_session.get(Article, article.id_article).active is False
    assert patch_article_flags(
        db_session,
        id_article=0,
        patch=ArticlePatch(active=True),
    ) is None
