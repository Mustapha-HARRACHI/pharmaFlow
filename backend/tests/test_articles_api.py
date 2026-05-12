from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import ArticleItem, DailyConsumption


def _create_payload(*, his_article_id: str, name: str) -> dict:
    return {
        "his_article_id": his_article_id,
        "name": name,
        "family_code": 900,
        "lot": "LOT-1",
        "date_permp": "2027-01-01",
        "date_1er_entree": "2026-01-01",
        "stock": "12",
        "pareto_classification": "A",
        "atc": "N02BE01",
        "cold_chain": True,
    }


def test_articles_crud_and_soft_delete(client: TestClient, db_session: Session) -> None:
    db_session.execute(delete(ArticleItem).where(ArticleItem.his_article_id.like("PYTEST-ARTICLE-%")))
    db_session.commit()

    create_response = client.post("/api/v1/articles", json=_create_payload(his_article_id="PYTEST-ARTICLE-1", name="Article 1"))
    assert create_response.status_code == 201
    created = create_response.json()
    article_id = created["id"]
    assert created["his_article_id"] == "PYTEST-ARTICLE-1"
    assert created["is_active"] is True

    list_response = client.get("/api/v1/articles?page=1&page_size=20&search=Article")
    assert list_response.status_code == 200
    assert list_response.json()["total"] >= 1
    by_his_id_response = client.get("/api/v1/articles?page=1&page_size=20&search=PYTEST-ARTICLE-1")
    assert by_his_id_response.status_code == 200
    assert any(item["id"] == article_id for item in by_his_id_response.json()["items"])
    by_lot_response = client.get("/api/v1/articles?page=1&page_size=20&search=LOT-1")
    assert by_lot_response.status_code == 200
    assert any(item["id"] == article_id for item in by_lot_response.json()["items"])

    update_payload = _create_payload(his_article_id="PYTEST-ARTICLE-1", name="Article 1 Updated")
    update_payload["pareto_classification"] = "B"
    update_payload["cold_chain"] = False
    update_response = client.put(f"/api/v1/articles/{article_id}", json=update_payload)
    assert update_response.status_code == 200
    assert update_response.json()["name"] == "Article 1 Updated"
    assert update_response.json()["pareto_classification"] == "B"
    assert update_response.json()["cold_chain"] is False

    delete_response = client.delete(f"/api/v1/articles/{article_id}")
    assert delete_response.status_code == 200

    row = db_session.scalar(select(ArticleItem).where(ArticleItem.id == article_id))
    assert row is not None
    assert row.is_active is False

    list_active_response = client.get("/api/v1/articles?page=1&page_size=20&search=Article")
    assert list_active_response.status_code == 200
    assert all(item["id"] != article_id for item in list_active_response.json()["items"])

    list_inactive_response = client.get("/api/v1/articles?page=1&page_size=20&include_inactive=true&search=Article")
    assert list_inactive_response.status_code == 200
    assert any(item["id"] == article_id for item in list_inactive_response.json()["items"])


def test_articles_family_groups_endpoint(client: TestClient, db_session: Session) -> None:
    db_session.execute(delete(ArticleItem).where(ArticleItem.his_article_id.like("PYTEST-ARTICLE-%")))
    db_session.add(
        ArticleItem(
            his_article_id="PYTEST-ARTICLE-FAM-1",
            name="Fam One",
            family_code=44,
            is_active=True,
        )
    )
    db_session.add(
        ArticleItem(
            his_article_id="PYTEST-ARTICLE-FAM-2",
            name="Fam Two",
            family_code=44,
            is_active=True,
        )
    )
    db_session.commit()

    response = client.get("/api/v1/articles/families")
    assert response.status_code == 200
    payload = response.json()
    assert any(item["value"] == 44 and item["count"] >= 2 for item in payload)


def test_create_article_rejects_invalid_family_code(client: TestClient) -> None:
    payload = _create_payload(his_article_id="PYTEST-ARTICLE-INVALID-FAM", name="Invalid Family")
    payload["family_code"] = 902
    response = client.post("/api/v1/articles", json=payload)
    assert response.status_code == 422
    assert "Family Code must be 900 or 901." in response.text


def test_create_article_rejects_future_first_entry_date(client: TestClient) -> None:
    payload = _create_payload(his_article_id="PYTEST-ARTICLE-FUTURE-DATE", name="Future Date")
    payload["date_1er_entree"] = (date.today() + timedelta(days=1)).isoformat()
    response = client.post("/api/v1/articles", json=payload)
    assert response.status_code == 422
    assert "Date 1er entree cannot be after today." in response.text


def test_create_article_rejects_non_integer_or_non_positive_stock(client: TestClient) -> None:
    decimal_payload = _create_payload(his_article_id="PYTEST-ARTICLE-STOCK-DEC", name="Decimal Stock")
    decimal_payload["stock"] = "1.5"
    decimal_response = client.post("/api/v1/articles", json=decimal_payload)
    assert decimal_response.status_code == 422
    assert "Stock must be a positive integer." in decimal_response.text

    zero_payload = _create_payload(his_article_id="PYTEST-ARTICLE-STOCK-ZERO", name="Zero Stock")
    zero_payload["stock"] = "0"
    zero_response = client.post("/api/v1/articles", json=zero_payload)
    assert zero_response.status_code == 422
    assert "Stock must be a positive integer." in zero_response.text


def test_create_article_rejects_missing_or_invalid_pareto(client: TestClient) -> None:
    missing_payload = _create_payload(his_article_id="PYTEST-ARTICLE-PARETO-MISS", name="Missing Pareto")
    missing_payload["pareto_classification"] = ""
    missing_response = client.post("/api/v1/articles", json=missing_payload)
    assert missing_response.status_code == 422
    assert "Pareto classification must be one of: A, B, C." in missing_response.text

    invalid_payload = _create_payload(his_article_id="PYTEST-ARTICLE-PARETO-INVALID", name="Invalid Pareto")
    invalid_payload["pareto_classification"] = "D"
    invalid_response = client.post("/api/v1/articles", json=invalid_payload)
    assert invalid_response.status_code == 422
    assert "Pareto classification must be one of: A, B, C." in invalid_response.text


def test_create_article_accepts_french_date_format(client: TestClient) -> None:
    payload = _create_payload(his_article_id="PYTEST-ARTICLE-DATE-FR", name="French Date")
    payload["date_1er_entree"] = "02/01/2026"
    payload["date_permp"] = "21/02/2027"
    response = client.post("/api/v1/articles", json=payload)
    assert response.status_code == 201
    body = response.json()
    assert body["date_1er_entree"] == "2026-01-02"
    assert body["date_permp"] == "2027-02-21"


def test_list_articles_supports_sorting(client: TestClient, db_session: Session) -> None:
    db_session.execute(delete(ArticleItem).where(ArticleItem.his_article_id.like("PYTEST-ARTICLE-SORT-%")))
    db_session.commit()

    first = _create_payload(his_article_id="PYTEST-ARTICLE-SORT-1", name="AAA ARTICLE")
    second = _create_payload(his_article_id="PYTEST-ARTICLE-SORT-2", name="ZZZ ARTICLE")
    assert client.post("/api/v1/articles", json=first).status_code == 201
    assert client.post("/api/v1/articles", json=second).status_code == 201

    asc = client.get("/api/v1/articles?page=1&page_size=20&search=PYTEST-ARTICLE-SORT-&sort_by=name&sort_dir=asc")
    assert asc.status_code == 200
    asc_names = [item["name"] for item in asc.json()["items"]]
    assert asc_names[:2] == ["AAA ARTICLE", "ZZZ ARTICLE"]

    desc = client.get("/api/v1/articles?page=1&page_size=20&search=PYTEST-ARTICLE-SORT-&sort_by=name&sort_dir=desc")
    assert desc.status_code == 200
    desc_names = [item["name"] for item in desc.json()["items"]]
    assert desc_names[:2] == ["ZZZ ARTICLE", "AAA ARTICLE"]


def test_article_consumption_dashboard_filters_by_range_and_period(client: TestClient, db_session: Session) -> None:
    db_session.execute(delete(DailyConsumption).where(DailyConsumption.idarticulo.like("PYTEST-ARTICLE-DASH-%")))
    db_session.execute(delete(ArticleItem).where(ArticleItem.his_article_id.like("PYTEST-ARTICLE-DASH-%")))
    db_session.commit()

    item = ArticleItem(
        his_article_id="PYTEST-ARTICLE-DASH-1",
        name="Pytest Dashboard Article",
        family_code=900,
        is_active=True,
    )
    db_session.add(item)
    db_session.flush()

    db_session.add_all(
        [
            DailyConsumption(
                import_batch_id=None,
                consumption_date=date(2026, 5, 10),
                item_id=item.id,
                idarticulo=item.his_article_id,
                service_id=None,
                total_quantity="5",
            ),
            DailyConsumption(
                import_batch_id=None,
                consumption_date=date(2026, 5, 11),
                item_id=item.id,
                idarticulo=item.his_article_id,
                service_id=None,
                total_quantity="7",
            ),
            DailyConsumption(
                import_batch_id=None,
                consumption_date=date(2026, 4, 1),
                item_id=item.id,
                idarticulo=item.his_article_id,
                service_id=None,
                total_quantity="100",
            ),
        ]
    )
    db_session.commit()

    response = client.get(
        f"/api/v1/articles/{item.id}/consumption-dashboard"
        "?start_date=2026-05-10&end_date=2026-05-12&period=daily"
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["consumption_count"] == 2
    assert payload["total_quantity"] == "12.0000"
    assert payload["period"] == "daily"
    assert len(payload["chart"]) == 3
    assert payload["rows"][0]["idarticulo"] == "PYTEST-ARTICLE-DASH-1"
    assert payload["rows"][0]["article_name"] == "Pytest Dashboard Article"
