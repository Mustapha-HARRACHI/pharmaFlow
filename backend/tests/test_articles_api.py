from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.main import app
from app.models import Article, AtcCode, AuditLog, Base, Commercial, Consommation, Depot, Therapy
from app.services.article_service import ARTICLE_IMAGE_PUBLIC_PREFIX, ARTICLE_IMAGE_UPLOAD_DIR


PYTEST_DEPOT_CODE = 9_998_001
PNG_BYTES = b"\x89PNG\r\n\x1a\npytest"
JPG_BYTES = b"\xff\xd8\xff\xe0pytest"
WEBP_BYTES = b"RIFF\x00\x00\x00\x00WEBPpytest"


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
def client(
    db_session: Session,
    auth_headers: dict[str, str],
) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app, headers=auth_headers) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def _create_article(
    db: Session,
    *,
    dci: str,
    nomenclature: str,
    famille_code: int = 900,
    description: str | None = None,
    chaine_froid: bool = False,
    active: bool = True,
) -> Article:
    article = Article(
        dci=dci,
        nomenclature=nomenclature,
        famille_code=famille_code,
        description=description,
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


def _add_consumption(
    db: Session,
    *,
    article: Article,
    qte: str,
    date_consommation: date = date(2026, 1, 1),
    famille_code: int | None = None,
    article_name: str | None = None,
) -> Consommation:
    consommation = Consommation(
        famille_code=article.famille_code if famille_code is None else famille_code,
        article=article.nomenclature if article_name is None else article_name,
        qte=Decimal(qte),
        date_consommation=date_consommation,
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


def _article_image_file_exists(public_path: str) -> bool:
    file_name = public_path.removeprefix(f"{ARTICLE_IMAGE_PUBLIC_PREFIX}/")
    return (ARTICLE_IMAGE_UPLOAD_DIR / file_name).exists()


def _create_payload(
    *,
    idarticulo: int = 9_998_501,
    dci: str | None = "  PARACETAMOL  ",
    nomenclature: str = " pytest api create article ",
    famille_code: int = 900,
    description: str | None = None,
    articulo: str = "PYTEST API CREATE ARTICLE",
    stock: int = 3,
    prix: str = "2.5000",
    code_depot: int = PYTEST_DEPOT_CODE,
    date_peremption: str | None = None,
) -> dict[str, Any]:
    return {
        "article": {
            "dci": dci,
            "nomenclature": nomenclature,
            "famille_code": famille_code,
            "description": description,
            "chaine_froid": False,
            "active": False,
        },
        "commercials": [
            {
                "idarticulo": idarticulo,
                "articulo": articulo,
                "stock": stock,
                "prix": prix,
                "code_depot": code_depot,
                "lot": "LOT-PYTEST",
                "date_peremption": date_peremption,
            }
        ],
    }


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
    _add_consumption(db_session, article=article, qte="5")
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
    assert item["image_path"] is None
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


def test_get_articles_filters_by_atc_and_class(client: TestClient, db_session: Session) -> None:
    expected = _create_article(
        db_session,
        dci="PARACETAMOL",
        nomenclature="PYTEST-API THERAPY MATCH",
    )
    _create_article(
        db_session,
        dci="AMOXICILLINE",
        nomenclature="PYTEST-API THERAPY HIDDEN",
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

    response = client.get(
        "/api/v1/articles",
        params={
            "search": "PYTEST-API THERAPY",
            "atc": "N02",
            "classe": "analgesiques",
            "page_size": 1,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["pages"] == 1
    assert payload["items"][0]["id_article"] == expected.id_article
    assert payload["items"][0]["atc"] == "N02BE01"
    assert payload["items"][0]["classe"] == "Analgésiques"


def test_get_articles_filters_by_empty_display_class(client: TestClient, db_session: Session) -> None:
    expected = _create_article(
        db_session,
        dci="PYTEST-API NO ATC MATCH",
        nomenclature="PYTEST-API EMPTY CLASS MATCH",
    )
    _create_article(
        db_session,
        dci="PARACETAMOL",
        nomenclature="PYTEST-API EMPTY CLASS HIDDEN",
    )
    _add_therapy_and_atc(
        db_session,
        niveau_2="N02",
        classe="Analgésiques",
        atc="N02BE01",
        dci="PARACETAMOL",
    )
    db_session.commit()

    response = client.get(
        "/api/v1/articles",
        params={
            "search": "PYTEST-API EMPTY CLASS",
            "classe": "—",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["items"][0]["id_article"] == expected.id_article
    assert payload["items"][0]["classe"] == "—"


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
    _add_consumption(db_session, article=first, qte="70")
    _add_consumption(db_session, article=second, qte="20")
    _add_consumption(db_session, article=third, qte="10")
    _add_consumption(db_session, article=inactive, qte="1000")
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


def test_get_articles_filters_by_cold_chain(client: TestClient, db_session: Session) -> None:
    cold = _create_article(
        db_session,
        dci="PYTEST-API COLD FILTER TRUE",
        nomenclature="PYTEST-API COLD FILTER TRUE",
        chaine_froid=True,
    )
    non_cold = _create_article(
        db_session,
        dci="PYTEST-API COLD FILTER FALSE",
        nomenclature="PYTEST-API COLD FILTER FALSE",
        chaine_froid=False,
    )
    db_session.commit()

    cold_response = client.get(
        "/api/v1/articles",
        params={"search": "PYTEST-API COLD FILTER", "chaine_froid": "true"},
    )
    non_cold_response = client.get(
        "/api/v1/articles",
        params={"search": "PYTEST-API COLD FILTER", "chaine_froid": "false"},
    )

    assert [item["id_article"] for item in cold_response.json()["items"]] == [cold.id_article]
    assert [item["id_article"] for item in non_cold_response.json()["items"]] == [non_cold.id_article]


def test_get_articles_sorts_by_family_code(client: TestClient, db_session: Session) -> None:
    family_902 = _create_article(
        db_session,
        dci="PYTEST-API FAMILY SORT 902",
        nomenclature="PYTEST-API FAMILY SORT 902",
        famille_code=902,
    )
    family_900 = _create_article(
        db_session,
        dci="PYTEST-API FAMILY SORT 900",
        nomenclature="PYTEST-API FAMILY SORT 900",
        famille_code=900,
    )
    db_session.commit()

    response = client.get(
        "/api/v1/articles",
        params={"search": "PYTEST-API FAMILY SORT", "sort_by": "famille_code", "sort_order": "asc"},
    )

    assert response.status_code == 200
    assert [item["id_article"] for item in response.json()["items"]] == [
        family_900.id_article,
        family_902.id_article,
    ]


def test_post_articles_creates_article_and_commercial_with_active_default(
    client: TestClient,
    db_session: Session,
) -> None:
    _ensure_depot(db_session)
    db_session.commit()

    response = client.post("/api/v1/articles", json=_create_payload())

    assert response.status_code == 200
    payload = response.json()
    assert payload["id_article"] is not None
    assert payload["dci"] == "paracetamol"
    assert payload["nomenclature"] == "PYTEST API CREATE ARTICLE"
    assert payload["active"] is True
    assert payload["commercials"][0]["idarticulo"] == 9_998_501
    assert payload["commercials"][0]["depot_label"] == "PYTEST-API DEPOT"
    article = db_session.get(Article, payload["id_article"])
    commercial = db_session.get(Commercial, 9_998_501)
    assert article is not None
    assert article.active is True
    assert commercial is not None
    assert commercial.id_article == article.id_article
    audit_log = db_session.scalar(
        select(AuditLog)
        .where(AuditLog.action.ilike(f"ARTICLE_CREATE id_article={article.id_article}%"))
        .order_by(AuditLog.id_audit.desc())
    )
    assert audit_log is not None
    assert audit_log.id_user is not None
    assert audit_log.date_action is not None


def test_post_articles_creates_article_with_manual_description(
    client: TestClient,
    db_session: Session,
) -> None:
    _ensure_depot(db_session)
    db_session.commit()

    response = client.post(
        "/api/v1/articles",
        json=_create_payload(
            idarticulo=9_998_502,
            description="  Description technique manuelle.  ",
        ),
    )

    assert response.status_code == 200
    assert response.json()["description"] == "Description technique manuelle."
    article = db_session.get(Article, response.json()["id_article"])
    assert article is not None
    assert article.description == "Description technique manuelle."


def test_post_articles_without_description_keeps_description_null(
    client: TestClient,
    db_session: Session,
) -> None:
    _ensure_depot(db_session)
    db_session.commit()

    response = client.post(
        "/api/v1/articles",
        json=_create_payload(idarticulo=9_998_503),
    )

    assert response.status_code == 200
    assert response.json()["description"] is None


def test_post_articles_creates_multiple_commercial_lines(client: TestClient, db_session: Session) -> None:
    _ensure_depot(db_session)
    payload = _create_payload(idarticulo=9_998_511)
    payload["commercials"].append(
        {
            "idarticulo": 9_998_512,
            "articulo": "PYTEST API CREATE SECOND",
            "stock": 5,
            "prix": "4.0000",
            "code_depot": PYTEST_DEPOT_CODE,
            "lot": None,
            "date_peremption": None,
        }
    )
    db_session.commit()

    response = client.post("/api/v1/articles", json=payload)

    assert response.status_code == 200
    assert [row["idarticulo"] for row in response.json()["commercials"]] == [9_998_511, 9_998_512]


def test_post_articles_empty_dci_stores_pas_de_dci_and_allows_matching_names(
    client: TestClient,
    db_session: Session,
) -> None:
    _ensure_depot(db_session)
    db_session.commit()
    payload = _create_payload(
        idarticulo=9_998_521,
        dci=" ",
        nomenclature="ROULEAU STERILISATION 200MMX200M",
        articulo="ROULEAU STERILISATION 200MMX200M",
    )

    response = client.post("/api/v1/articles", json=payload)

    assert response.status_code == 200
    assert response.json()["dci"] == "Pas de Dci"
    assert response.json()["nomenclature"] == response.json()["commercials"][0]["articulo"]


@pytest.mark.parametrize(
    ("file_name", "content", "content_type"),
    [
        ("pytest-image.png", PNG_BYTES, "image/png"),
        ("pytest-image.jpg", JPG_BYTES, "image/jpeg"),
        ("pytest-image.jpeg", JPG_BYTES, "image/jpeg"),
        ("pytest-image.webp", WEBP_BYTES, "image/webp"),
    ],
)
def test_upload_article_image_accepts_supported_image_formats(
    client: TestClient,
    db_session: Session,
    file_name: str,
    content: bytes,
    content_type: str,
) -> None:
    article = _create_article(
        db_session,
        dci=f"PYTEST-API IMAGE {file_name}",
        nomenclature=f"PYTEST-API IMAGE {file_name}",
    )
    db_session.commit()

    response = client.post(
        f"/api/v1/articles/{article.id_article}/image",
        files={"image": (file_name, content, content_type)},
    )

    assert response.status_code == 200
    image_path = response.json()["image_path"]
    assert image_path.startswith(f"{ARTICLE_IMAGE_PUBLIC_PREFIX}/article_{article.id_article}_")
    assert _article_image_file_exists(image_path)
    db_session.refresh(article)
    assert article.image_path == image_path

    deleted = client.delete(f"/api/v1/articles/{article.id_article}/image")
    assert deleted.status_code == 200
    assert not _article_image_file_exists(image_path)


def test_upload_article_image_rejects_non_image_file(client: TestClient, db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-API IMAGE INVALID",
        nomenclature="PYTEST-API IMAGE INVALID",
    )
    db_session.commit()

    response = client.post(
        f"/api/v1/articles/{article.id_article}/image",
        files={"image": ("pytest-invalid.txt", b"not-an-image", "text/plain")},
    )

    assert response.status_code == 400
    assert "Format image invalide" in response.json()["detail"]
    db_session.refresh(article)
    assert article.image_path is None


def test_upload_article_image_replaces_and_delete_removes_image(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-API IMAGE REPLACE",
        nomenclature="PYTEST-API IMAGE REPLACE",
    )
    db_session.commit()

    first = client.post(
        f"/api/v1/articles/{article.id_article}/image",
        files={"image": ("first.png", PNG_BYTES, "image/png")},
    )
    assert first.status_code == 200
    first_path = first.json()["image_path"]
    assert _article_image_file_exists(first_path)

    second = client.post(
        f"/api/v1/articles/{article.id_article}/image",
        files={"image": ("second.webp", WEBP_BYTES, "image/webp")},
    )
    assert second.status_code == 200
    second_path = second.json()["image_path"]
    assert second_path != first_path
    assert not _article_image_file_exists(first_path)
    assert _article_image_file_exists(second_path)

    deleted = client.delete(f"/api/v1/articles/{article.id_article}/image")

    assert deleted.status_code == 200
    assert deleted.json()["image_path"] is None
    assert not _article_image_file_exists(second_path)


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (_create_payload(idarticulo=9_998_531, nomenclature=" "), "Nomenclature obligatoire."),
        (_create_payload(idarticulo=9_998_532, famille_code=999), "Famille invalide."),
        ({**_create_payload(idarticulo=9_998_533), "commercials": []}, "Au moins une ligne commerciale est obligatoire."),
        (_create_payload(idarticulo=9_998_534, stock=0), "Stock invalide."),
        (_create_payload(idarticulo=9_998_535, prix="0"), "Prix invalide."),
        (_create_payload(idarticulo=9_998_536, code_depot=123456), "Dépôt introuvable."),
        (
            _create_payload(idarticulo=9_998_537, date_peremption=(date.today() - timedelta(days=1)).isoformat()),
            "Date de péremption déjà dépassée.",
        ),
    ],
)
def test_post_articles_rejects_invalid_payloads(
    client: TestClient,
    db_session: Session,
    payload: dict[str, Any],
    message: str,
) -> None:
    _ensure_depot(db_session)
    db_session.commit()

    response = client.post("/api/v1/articles", json=payload)

    assert response.status_code == 400
    assert response.json()["detail"] == message


def test_post_articles_rejects_duplicate_commercial_ids_and_rolls_back(
    client: TestClient,
    db_session: Session,
) -> None:
    _ensure_depot(db_session)
    existing = _create_article(
        db_session,
        dci="PYTEST-API DUP",
        nomenclature="PYTEST-API DUP",
    )
    _add_commercial(db_session, idarticulo=9_998_541, article=existing, stock=1, prix="1.0000")
    db_session.commit()

    duplicate_db = client.post("/api/v1/articles", json=_create_payload(idarticulo=9_998_541))
    assert duplicate_db.status_code == 400
    assert duplicate_db.json()["detail"] == "Id article commercial déjà utilisé."

    payload = _create_payload(idarticulo=9_998_542)
    payload["article"]["nomenclature"] = "PYTEST API ROLLBACK DUP"
    payload["commercials"].append(
        {
            "idarticulo": 9_998_542,
            "articulo": "PYTEST API DUP IN REQUEST",
            "stock": 1,
            "prix": "1.0000",
            "code_depot": PYTEST_DEPOT_CODE,
        }
    )
    duplicate_request = client.post("/api/v1/articles", json=payload)

    assert duplicate_request.status_code == 400
    assert duplicate_request.json()["detail"] == "Id article commercial dupliqué dans la requête."
    assert db_session.scalar(select(Article).where(Article.nomenclature == "PYTEST API ROLLBACK DUP")) is None


def test_get_article_detail_returns_commercial_lines(client: TestClient, db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-API DETAIL",
        nomenclature="PYTEST-API DETAIL",
        description="Description visible sur la fiche.",
    )
    _add_commercial(db_session, idarticulo=9_998_551, article=article, stock=2, prix="3.0000")
    db_session.commit()

    response = client.get(f"/api/v1/articles/{article.id_article}")

    assert response.status_code == 200
    payload = response.json()
    assert payload["id_article"] == article.id_article
    assert payload["description"] == "Description visible sur la fiche."
    assert payload["commercials"][0]["idarticulo"] == 9_998_551
    assert payload["commercials"][0]["depot_label"] == "PYTEST-API DEPOT"


def test_get_article_view_returns_contract_with_demand_profile(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_article(
        db_session,
        dci="PARACETAMOL",
        nomenclature="PYTEST-API VIEW 900",
        famille_code=900,
        description="Description métier affichable.",
        chaine_froid=True,
        active=True,
    )
    _add_commercial(db_session, idarticulo=9_998_701, article=article, stock=4, prix="2.5000")
    _add_commercial(db_session, idarticulo=9_998_702, article=article, stock=2, prix="5.0000")
    for week in range(5):
        _add_consumption(
            db_session,
            article=article,
            qte="10",
            date_consommation=date(2026, 1, 1) + timedelta(days=week * 7),
        )
    _add_therapy_and_atc(db_session)
    db_session.commit()

    response = client.get(f"/api/v1/articles/{article.id_article}/view")
    list_response = client.get("/api/v1/articles")

    assert response.status_code == 200
    payload = response.json()
    list_item = next(
        item for item in list_response.json()["items"]
        if item["id_article"] == article.id_article
    )
    assert set(payload) == {
        "article",
        "stock_summary",
        "commercial_lines",
        "consumptions",
        "abc_class",
        "demand_profile",
        "can_forecast",
    }
    assert payload["abc_class"] == list_item["abc_class"]
    assert payload["article"] == {
        "id_article": article.id_article,
        "dci": "PARACETAMOL",
        "nomenclature": "PYTEST-API VIEW 900",
        "famille_code": 900,
        "famille_label": "F-MEDICAMENTS",
        "description": "Description métier affichable.",
        "image_path": None,
        "chaine_froid": True,
        "active": True,
        "atc": "N02BE01",
        "niveau_2": "N02",
        "classe": "Analgésiques",
    }
    assert payload["stock_summary"]["total_stock"] == 6
    assert _decimal(payload["stock_summary"]["stock_value"]) == Decimal("20.0000")
    assert _decimal(payload["stock_summary"]["prix_moy"]) == Decimal("3.7500")
    assert _decimal(payload["stock_summary"]["prix_max"]) == Decimal("5.0000")
    assert payload["stock_summary"]["commercial_lines_count"] == 2
    assert [line["idarticulo"] for line in payload["commercial_lines"]] == [9_998_701, 9_998_702]
    assert _decimal(payload["commercial_lines"][0]["valeur_stock"]) == Decimal("10.0000")
    assert _decimal(payload["commercial_lines"][1]["valeur_stock"]) == Decimal("10.0000")
    assert _decimal(payload["consumptions"]["total_quantity"]) == Decimal("50.0000")
    assert payload["consumptions"]["first_date"] == "2026-01-01"
    assert payload["consumptions"]["last_date"] == "2026-01-29"
    assert len(payload["consumptions"]["rows"]) == 5
    assert len(payload["consumptions"]["chart"]) == 5
    assert payload["can_forecast"] is True
    assert payload["demand_profile"]["demand_class"] == "smooth"
    assert payload["demand_profile"]["adi"] == 1
    assert payload["demand_profile"]["cv2"] == 0
    assert payload["demand_profile"]["total_weeks"] == 5
    assert payload["demand_profile"]["positive_weeks"] == 5


def test_get_article_view_skips_demand_profile_for_non_900_family(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_article(
        db_session,
        dci="Pas de Dci",
        nomenclature="PYTEST-API VIEW NON MED",
        famille_code=901,
    )
    _add_commercial(db_session, idarticulo=9_998_711, article=article, stock=3, prix="2.0000")
    for week in range(5):
        _add_consumption(
            db_session,
            article=article,
            qte="5",
            date_consommation=date(2026, 2, 1) + timedelta(days=week * 7),
        )
    db_session.commit()

    response = client.get(f"/api/v1/articles/{article.id_article}/view")

    assert response.status_code == 200
    payload = response.json()
    assert payload["article"]["famille_code"] == 901
    assert payload["demand_profile"] is None
    assert payload["can_forecast"] is False


@pytest.mark.parametrize("positive_weeks", [2, 3, 4])
def test_get_article_view_returns_profile_without_forecast_for_two_to_four_positive_weeks(
    client: TestClient,
    db_session: Session,
    positive_weeks: int,
) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-API INSUFFICIENT",
        nomenclature=f"PYTEST-API VIEW {positive_weeks} POSITIVE WEEKS",
        famille_code=900,
    )
    _add_commercial(db_session, idarticulo=9_998_721, article=article, stock=1, prix="1.0000")
    for week in range(positive_weeks):
        _add_consumption(
            db_session,
            article=article,
            qte="5",
            date_consommation=date(2026, 3, 2) + timedelta(days=week * 7),
        )
    db_session.commit()

    response = client.get(f"/api/v1/articles/{article.id_article}/view")

    assert response.status_code == 200
    payload = response.json()
    assert payload["demand_profile"]["demand_class"] == "smooth"
    assert payload["demand_profile"]["adi"] == 1
    assert payload["demand_profile"]["cv2"] == 0
    assert payload["demand_profile"]["total_weeks"] == positive_weeks
    assert payload["demand_profile"]["positive_weeks"] == positive_weeks
    assert payload["can_forecast"] is False
    assert _decimal(payload["consumptions"]["total_quantity"]) == Decimal(
        f"{positive_weeks * 5}.0000"
    )


@pytest.mark.parametrize("positive_weeks", [0, 1])
def test_get_article_view_returns_no_profile_or_forecast_with_fewer_than_two_positive_weeks(
    client: TestClient,
    db_session: Session,
    positive_weeks: int,
) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-API MINIMUM PROFILE",
        nomenclature=f"PYTEST-API VIEW {positive_weeks} PROFILE WEEKS",
        famille_code=900,
    )
    if positive_weeks == 1:
        _add_consumption(
            db_session,
            article=article,
            qte="5",
            date_consommation=date(2026, 3, 4),
        )
    db_session.commit()

    response = client.get(f"/api/v1/articles/{article.id_article}/view")

    assert response.status_code == 200
    payload = response.json()
    assert payload["demand_profile"] is None
    assert payload["can_forecast"] is False


def test_get_article_view_missing_returns_404(client: TestClient) -> None:
    response = client.get("/api/v1/articles/999999999/view")

    assert response.status_code == 404
    assert response.json()["detail"] == "Article introuvable."


def test_get_article_options_returns_families_and_depots(client: TestClient, db_session: Session) -> None:
    _ensure_depot(db_session)
    db_session.commit()

    response = client.get("/api/v1/articles/options")

    assert response.status_code == 200
    payload = response.json()
    assert {"famille_code": 900, "label": "F-MEDICAMENTS"} in payload["families"]
    assert {"code_depot": PYTEST_DEPOT_CODE, "depot": "PYTEST-API DEPOT"} in payload["depots"]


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
    audit_log = db_session.scalar(
        select(AuditLog)
        .where(AuditLog.action == f'ARTICLE_UPDATE id_article={article.id_article} fields="chaine_froid"')
    )
    assert audit_log is not None
    assert audit_log.id_user is not None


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
    audit_log = db_session.scalar(
        select(AuditLog)
        .where(AuditLog.action == f'ARTICLE_DEACTIVATE id_article={article.id_article} fields="active"')
    )
    assert audit_log is not None
    assert audit_log.id_user is not None


def test_patch_article_updates_identity_fields(client: TestClient, db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-API PATCH OLD",
        nomenclature="PYTEST-API PATCH OLD",
        famille_code=900,
    )
    db_session.commit()

    response = client.patch(
        f"/api/v1/articles/{article.id_article}",
        json={
            "dci": "",
            "nomenclature": " pytest api patch new ",
            "famille_code": 901,
        },
    )

    assert response.status_code == 200
    assert response.json()["dci"] == "Pas de Dci"
    assert response.json()["nomenclature"] == "PYTEST API PATCH NEW"
    assert response.json()["famille_code"] == 901
    row = db_session.get(Article, article.id_article)
    assert row is not None
    assert row.dci == "Pas de Dci"
    assert row.nomenclature == "PYTEST API PATCH NEW"
    assert row.famille_code == 901


def test_patch_article_updates_and_clears_description(client: TestClient, db_session: Session) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-API PATCH DESCRIPTION",
        nomenclature="PYTEST-API PATCH DESCRIPTION",
        description="Ancienne description",
    )
    db_session.commit()

    update_response = client.patch(
        f"/api/v1/articles/{article.id_article}",
        json={"description": "  Nouvelle description métier.  "},
    )
    assert update_response.status_code == 200
    row = db_session.get(Article, article.id_article)
    assert row is not None
    assert row.description == "Nouvelle description métier."
    detail_response = client.get(f"/api/v1/articles/{article.id_article}")
    assert detail_response.status_code == 200
    assert detail_response.json()["description"] == "Nouvelle description métier."

    clear_response = client.patch(
        f"/api/v1/articles/{article.id_article}",
        json={"description": "   "},
    )
    assert clear_response.status_code == 200
    db_session.refresh(row)
    assert row.description is None
    cleared_detail_response = client.get(f"/api/v1/articles/{article.id_article}")
    assert cleared_detail_response.status_code == 200
    assert cleared_detail_response.json()["description"] is None


def test_patch_article_missing_returns_404_with_french_message(client: TestClient) -> None:
    response = client.patch("/api/v1/articles/999999999", json={"active": False})

    assert response.status_code == 404
    assert response.json()["detail"] == "Article introuvable."


def test_article_commercial_endpoints_list_create_and_patch(
    client: TestClient,
    db_session: Session,
) -> None:
    article = _create_article(
        db_session,
        dci="PYTEST-API COMMERCIAL CRUD",
        nomenclature="PYTEST-API COMMERCIAL CRUD",
    )
    _add_commercial(db_session, idarticulo=9_998_601, article=article, stock=2, prix="1.0000")
    db_session.commit()

    list_response = client.get(f"/api/v1/articles/{article.id_article}/commercials")
    assert list_response.status_code == 200
    assert [row["idarticulo"] for row in list_response.json()] == [9_998_601]

    create_response = client.post(
        f"/api/v1/articles/{article.id_article}/commercials",
        json={
            "idarticulo": 9_998_602,
            "articulo": "PYTEST-API COMMERCIAL NEW",
            "stock": 6,
            "prix": "7.0000",
            "code_depot": PYTEST_DEPOT_CODE,
            "lot": "LOT-NEW",
            "date_peremption": (date.today() + timedelta(days=30)).isoformat(),
        },
    )
    assert create_response.status_code == 200
    assert create_response.json()["idarticulo"] == 9_998_602

    patch_response = client.patch(
        f"/api/v1/articles/{article.id_article}/commercials/9998602",
        json={
            "stock": 8,
            "prix": "9.0000",
            "lot": "LOT-PATCHED",
            "date_peremption": None,
            "code_depot": PYTEST_DEPOT_CODE,
        },
    )
    assert patch_response.status_code == 200
    assert patch_response.json()["stock"] == 8
    assert _decimal(patch_response.json()["prix"]) == Decimal("9.0000")
    assert patch_response.json()["lot"] == "LOT-PATCHED"
    assert patch_response.json()["date_peremption"] is None


def test_patch_commercial_rejects_line_not_linked_to_article(client: TestClient, db_session: Session) -> None:
    first = _create_article(
        db_session,
        dci="PYTEST-API COMMERCIAL OWNER 1",
        nomenclature="PYTEST-API COMMERCIAL OWNER 1",
    )
    second = _create_article(
        db_session,
        dci="PYTEST-API COMMERCIAL OWNER 2",
        nomenclature="PYTEST-API COMMERCIAL OWNER 2",
    )
    _add_commercial(db_session, idarticulo=9_998_611, article=second, stock=2, prix="1.0000")
    db_session.commit()

    response = client.patch(
        f"/api/v1/articles/{first.id_article}/commercials/9998611",
        json={"stock": 3},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Ligne commerciale introuvable."
