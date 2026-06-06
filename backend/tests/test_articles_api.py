from __future__ import annotations

from collections.abc import Generator
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.main import app
from app.models import Article, AtcCode, Base, Commercial, Depot, Therapy


PYTEST_DEPOT_CODE = 9_998_001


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
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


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

    depot = Depot(code_depot=PYTEST_DEPOT_CODE, depot="PYTEST-API DEPOT")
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
        articulo=f"PYTEST-API COMMERCIAL {idarticulo}",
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


def test_get_articles_returns_redesigned_list_response(client: TestClient, db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="PARACETAMOL",
        nomenclature="PYTEST-API LIST PARACETAMOL",
        famille_code=900,
        chaine_froid=True,
        active=True,
    )
    _add_commercial(db_session, idarticulo=9_998_101, article=article, stock=4, prix="2.5000")
    _add_commercial(db_session, idarticulo=9_998_102, article=article, stock=2, prix="5.0000")
    _add_therapy_and_atc(db_session)
    db_session.commit()

    response = client.get("/api/v1/articles", params={"search": "PYTEST-API LIST"})

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"items", "total", "page", "page_size", "pages", "stats", "families"}
    assert payload["total"] == 1
    assert payload["page"] == 1
    assert payload["page_size"] == 20
    assert payload["pages"] == 1
    assert payload["stats"]["total"] == 1
    assert payload["families"][0] == {
        "famille_code": 900,
        "label": "F-MEDICAMENTS",
        "count": 1,
    }

    item = payload["items"][0]
    assert item["id_article"] == article.id_article
    assert item["dci"] == "PARACETAMOL"
    assert item["nomenclature"] == "PYTEST-API LIST PARACETAMOL"
    assert item["famille_code"] == 900
    assert item["famille_label"] == "F-MEDICAMENTS"
    assert item["atc"] == "N02BE01"
    assert item["niveau_2"] == "N02"
    assert item["classe"] == "Analgésiques"
    assert item["abc_class"] in {"A", "B", "C"}
    assert _decimal(item["stock_value"]) == Decimal("20.0000")
    assert _decimal(item["prix_moy"]) == Decimal("3.7500")
    assert _decimal(item["prix_max"]) == Decimal("5.0000")
    assert item["chaine_froid"] is True
    assert item["active"] is True


def test_get_articles_search_filters_by_nomenclature_only(client: TestClient, db_session: Session) -> None:
    visible = _create_article(
        db_session,
        dci="PYTEST-API SEARCH DCI",
        nomenclature="PYTEST-API SEARCH-MATCH ARTICLE",
    )
    _create_article(
        db_session,
        dci="PYTEST-API SEARCH-MATCH DCI",
        nomenclature="PYTEST-API HIDDEN ARTICLE",
    )
    db_session.commit()

    response = client.get("/api/v1/articles", params={"search": "SEARCH-MATCH"})

    assert response.status_code == 200
    item_ids = [item["id_article"] for item in response.json()["items"]]
    assert item_ids == [visible.id_article]


def test_get_articles_filters_by_family(client: TestClient, db_session: Session) -> None:
    expected = _create_article(
        db_session,
        dci="PYTEST-API FAMILY MED",
        nomenclature="PYTEST-API FAMILY COMMON MED",
        famille_code=900,
    )
    _create_article(
        db_session,
        dci="PYTEST-API FAMILY LAIT",
        nomenclature="PYTEST-API FAMILY COMMON LAIT",
        famille_code=902,
    )
    db_session.commit()

    response = client.get(
        "/api/v1/articles",
        params={"search": "PYTEST-API FAMILY COMMON", "famille_code": 900},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["items"][0]["id_article"] == expected.id_article
    assert payload["items"][0]["famille_code"] == 900


def test_get_articles_pas_de_dci_returns_device_display(client: TestClient, db_session: Session) -> None:
    _create_article(
        db_session,
        dci="Pas de Dci",
        nomenclature="PYTEST-API DEVICE ARTICLE",
        famille_code=901,
    )
    db_session.commit()

    response = client.get("/api/v1/articles", params={"search": "PYTEST-API DEVICE"})

    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["atc"] == "—"
    assert item["classe"] == "Dispositif médical"


def test_get_articles_returns_active_before_inactive(client: TestClient, db_session: Session) -> None:
    inactive = _create_article(
        db_session,
        dci="PYTEST-API ORDER INACTIVE",
        nomenclature="PYTEST-API ORDER AAA INACTIVE",
        active=False,
    )
    active = _create_article(
        db_session,
        dci="PYTEST-API ORDER ACTIVE",
        nomenclature="PYTEST-API ORDER ZZZ ACTIVE",
        active=True,
    )
    db_session.commit()

    response = client.get("/api/v1/articles", params={"search": "PYTEST-API ORDER"})

    assert response.status_code == 200
    item_ids = [item["id_article"] for item in response.json()["items"]]
    assert item_ids == [active.id_article, inactive.id_article]


def test_get_articles_rejects_invalid_sort_and_active_params(client: TestClient) -> None:
    invalid_sort = client.get("/api/v1/articles", params={"sort_by": "nomenclature"})
    invalid_order = client.get("/api/v1/articles", params={"sort_order": "up"})
    invalid_filter = client.get("/api/v1/articles", params={"active_filter": "archived"})

    assert invalid_sort.status_code == 400
    assert invalid_sort.json()["detail"] == "Tri invalide."
    assert invalid_order.status_code == 400
    assert invalid_order.json()["detail"] == "Ordre de tri invalide."
    assert invalid_filter.status_code == 400
    assert invalid_filter.json()["detail"] == "Filtre actif invalide."


def test_get_articles_filters_by_active_status(client: TestClient, db_session: Session) -> None:
    active = _create_article(
        db_session,
        dci="PYTEST-API ACTIVE FILTER ACTIVE",
        nomenclature="PYTEST-API ACTIVE FILTER ACTIVE",
        active=True,
    )
    inactive = _create_article(
        db_session,
        dci="PYTEST-API ACTIVE FILTER INACTIVE",
        nomenclature="PYTEST-API ACTIVE FILTER INACTIVE",
        active=False,
    )
    db_session.commit()

    active_response = client.get(
        "/api/v1/articles",
        params={"search": "PYTEST-API ACTIVE FILTER", "active_filter": "active"},
    )
    inactive_response = client.get(
        "/api/v1/articles",
        params={"search": "PYTEST-API ACTIVE FILTER", "active_filter": "inactive"},
    )
    all_response = client.get(
        "/api/v1/articles",
        params={"search": "PYTEST-API ACTIVE FILTER", "active_filter": "all"},
    )

    assert [item["id_article"] for item in active_response.json()["items"]] == [active.id_article]
    assert [item["id_article"] for item in inactive_response.json()["items"]] == [inactive.id_article]
    assert [item["id_article"] for item in all_response.json()["items"]] == [active.id_article, inactive.id_article]


def test_get_articles_sorts_abc_and_keeps_empty_last(client: TestClient, db_session: Session) -> None:
    first = _create_article(db_session, dci="PYTEST-API ABC 1", nomenclature="PYTEST-API ABC 1")
    second = _create_article(db_session, dci="PYTEST-API ABC 2", nomenclature="PYTEST-API ABC 2")
    third = _create_article(db_session, dci="PYTEST-API ABC 3", nomenclature="PYTEST-API ABC 3")
    inactive = _create_article(
        db_session,
        dci="PYTEST-API ABC INACTIVE",
        nomenclature="PYTEST-API ABC INACTIVE",
        active=False,
    )
    _add_commercial(db_session, idarticulo=9_998_201, article=first, stock=70, prix="1.0000")
    _add_commercial(db_session, idarticulo=9_998_202, article=second, stock=20, prix="1.0000")
    _add_commercial(db_session, idarticulo=9_998_203, article=third, stock=10, prix="1.0000")
    _add_commercial(db_session, idarticulo=9_998_204, article=inactive, stock=1000, prix="1.0000")
    db_session.commit()

    asc = client.get(
        "/api/v1/articles",
        params={"search": "PYTEST-API ABC", "sort_by": "abc", "sort_order": "asc"},
    )
    desc = client.get(
        "/api/v1/articles",
        params={"search": "PYTEST-API ABC", "sort_by": "abc", "sort_order": "desc"},
    )

    assert [item["abc_class"] for item in asc.json()["items"]] == ["A", "B", "C", "—"]
    assert asc.json()["items"][-1]["id_article"] == inactive.id_article
    assert [item["abc_class"] for item in desc.json()["items"]] == ["C", "B", "A", "—"]
    assert desc.json()["items"][-1]["id_article"] == inactive.id_article


def test_get_articles_sorts_prices_and_keeps_null_last(client: TestClient, db_session: Session) -> None:
    low = _create_article(db_session, dci="PYTEST-API PRICE LOW", nomenclature="PYTEST-API PRICE LOW")
    high = _create_article(db_session, dci="PYTEST-API PRICE HIGH", nomenclature="PYTEST-API PRICE HIGH")
    missing = _create_article(db_session, dci="PYTEST-API PRICE MISSING", nomenclature="PYTEST-API PRICE MISSING")
    inactive = _create_article(
        db_session,
        dci="PYTEST-API PRICE INACTIVE",
        nomenclature="PYTEST-API PRICE INACTIVE",
        active=False,
    )
    _add_commercial(db_session, idarticulo=9_998_301, article=low, stock=1, prix="1.0000")
    _add_commercial(db_session, idarticulo=9_998_302, article=low, stock=1, prix="3.0000")
    _add_commercial(db_session, idarticulo=9_998_303, article=high, stock=1, prix="9.0000")
    _add_commercial(db_session, idarticulo=9_998_304, article=inactive, stock=1, prix="0.5000")
    db_session.commit()

    asc = client.get(
        "/api/v1/articles",
        params={"search": "PYTEST-API PRICE", "sort_by": "prix_moy", "sort_order": "asc"},
    )
    desc = client.get(
        "/api/v1/articles",
        params={"search": "PYTEST-API PRICE", "sort_by": "prix_moy", "sort_order": "desc"},
    )
    max_desc = client.get(
        "/api/v1/articles",
        params={"search": "PYTEST-API PRICE", "sort_by": "prix_max", "sort_order": "desc"},
    )

    assert [item["id_article"] for item in asc.json()["items"]] == [
        low.id_article,
        high.id_article,
        missing.id_article,
        inactive.id_article,
    ]
    assert [item["id_article"] for item in desc.json()["items"]] == [
        high.id_article,
        low.id_article,
        missing.id_article,
        inactive.id_article,
    ]
    assert [item["id_article"] for item in max_desc.json()["items"]] == [
        high.id_article,
        low.id_article,
        missing.id_article,
        inactive.id_article,
    ]


def test_patch_article_updates_chaine_froid(client: TestClient, db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-API PATCH COLD",
        nomenclature="PYTEST-API PATCH COLD",
        chaine_froid=False,
    )
    db_session.commit()

    response = client.patch(
        f"/api/v1/articles/{article.id_article}",
        json={"chaine_froid": True},
    )

    assert response.status_code == 200
    assert response.json()["chaine_froid"] is True
    assert db_session.get(Article, article.id_article).chaine_froid is True


def test_patch_article_sets_active_false_without_deleting(client: TestClient, db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-API PATCH ACTIVE",
        nomenclature="PYTEST-API PATCH ACTIVE",
        active=True,
    )
    db_session.commit()

    response = client.patch(
        f"/api/v1/articles/{article.id_article}",
        json={"active": False},
    )

    assert response.status_code == 200
    assert response.json()["active"] is False
    row = db_session.get(Article, article.id_article)
    assert row is not None
    assert row.active is False


def test_patch_article_missing_returns_404_with_french_message(client: TestClient) -> None:
    response = client.patch("/api/v1/articles/999999999", json={"active": False})

    assert response.status_code == 404
    assert response.json()["detail"] == "Article introuvable."
