from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import pandas as pd

from app.schemas.imports import ImportClass
from app.services import import_insertion_service
from app.services.import_insertion_service import (
    insert_articles_dataframe,
    insert_consommations_dataframe,
    insert_dataframe,
)


@dataclass
class FakeArticle:
    id_article: int


def _article_dataframe(**overrides: object) -> pd.DataFrame:
    row: dict[str, object] = {
        "idarticulo": 1001,
        "articulo": "DOLIPRANE CP 500MG (PARACETAMOL)",
        "stock": 10,
        "prix": "2.50",
        "lot": "L-1",
        "date_peremption": date(2027, 1, 1),
        "dci": "paracetamol",
        "famille_code": 900,
        "depot": 2,
        "nomenclature": "PARACETAMOL CP 500MG",
    }
    row.update(overrides)
    return pd.DataFrame([row])


def _consommation_dataframe(**overrides: object) -> pd.DataFrame:
    row: dict[str, object] = {
        "famille_code": 900,
        "article": "PARACETAMOL CP 500MG",
        "date_consommation": date(2026, 1, 1),
        "qte": 15,
    }
    row.update(overrides)
    return pd.DataFrame([row])


def test_insert_articles_dataframe_calls_article_and_commercial_helpers(monkeypatch) -> None:
    calls: dict[str, list[dict[str, object]]] = {"articles": [], "commercials": []}

    def fake_get_or_create_article(db, **kwargs):
        calls["articles"].append(kwargs)
        return FakeArticle(id_article=42)

    def fake_upsert_commercial(db, **kwargs):
        calls["commercials"].append(kwargs)

    monkeypatch.setattr(import_insertion_service.import_repository, "get_or_create_article", fake_get_or_create_article)
    monkeypatch.setattr(import_insertion_service.import_repository, "upsert_commercial", fake_upsert_commercial)

    result = insert_articles_dataframe(object(), _article_dataframe())

    assert result.rows_received == 1
    assert result.rows_inserted_or_updated == 1
    assert result.rows_skipped == 0
    assert calls["articles"] == [
        {"dci": "paracetamol", "nomenclature": "PARACETAMOL CP 500MG", "famille_code": 900}
    ]
    assert calls["commercials"][0]["id_article"] == 42
    assert calls["commercials"][0]["articulo"] == "DOLIPRANE CP 500MG (PARACETAMOL)"


def test_insert_articles_dataframe_ignores_imported_description_column(monkeypatch) -> None:
    article_calls: list[dict[str, object]] = []

    def fake_get_or_create_article(db, **kwargs):
        article_calls.append(kwargs)
        return FakeArticle(id_article=42)

    monkeypatch.setattr(
        import_insertion_service.import_repository,
        "get_or_create_article",
        fake_get_or_create_article,
    )
    monkeypatch.setattr(
        import_insertion_service.import_repository,
        "upsert_commercial",
        lambda *_args, **_kwargs: None,
    )

    result = insert_articles_dataframe(
        object(),
        _article_dataframe(description="Description venant du fichier"),
    )

    assert result.rows_inserted_or_updated == 1
    assert article_calls == [
        {"dci": "paracetamol", "nomenclature": "PARACETAMOL CP 500MG", "famille_code": 900}
    ]


def test_insert_articles_dataframe_skips_invalid_idarticulo(monkeypatch) -> None:
    monkeypatch.setattr(
        import_insertion_service.import_repository,
        "get_or_create_article",
        lambda *_args, **_kwargs: FakeArticle(id_article=42),
    )

    result = insert_articles_dataframe(object(), _article_dataframe(idarticulo="bad-id"))

    assert result.rows_received == 1
    assert result.rows_inserted_or_updated == 0
    assert result.rows_skipped == 1
    assert "idarticulo must be an integer" in result.errors[0]


def test_insert_articles_dataframe_converts_prix_to_decimal(monkeypatch) -> None:
    commercial_calls: list[dict[str, object]] = []

    monkeypatch.setattr(
        import_insertion_service.import_repository,
        "get_or_create_article",
        lambda *_args, **_kwargs: FakeArticle(id_article=42),
    )
    monkeypatch.setattr(
        import_insertion_service.import_repository,
        "upsert_commercial",
        lambda _db, **kwargs: commercial_calls.append(kwargs),
    )

    result = insert_articles_dataframe(object(), _article_dataframe(prix="3.75"))

    assert result.rows_inserted_or_updated == 1
    assert commercial_calls[0]["prix"] == Decimal("3.75")


def test_insert_consommations_dataframe_calls_upsert_for_valid_rows(monkeypatch) -> None:
    consommation_calls: list[dict[str, object]] = []
    monkeypatch.setattr(
        import_insertion_service.import_repository,
        "upsert_consommation",
        lambda _db, **kwargs: consommation_calls.append(kwargs),
    )

    result = insert_consommations_dataframe(object(), _consommation_dataframe())

    assert result.rows_received == 1
    assert result.rows_inserted_or_updated == 1
    assert result.rows_skipped == 0
    assert consommation_calls == [
        {
            "famille_code": 900,
            "article": "PARACETAMOL CP 500MG",
            "date_consommation": date(2026, 1, 1),
            "qte": Decimal("15"),
        }
    ]


def test_insert_consommations_dataframe_accepts_decimal_comma_qte(monkeypatch) -> None:
    consommation_calls: list[dict[str, object]] = []
    monkeypatch.setattr(
        import_insertion_service.import_repository,
        "upsert_consommation",
        lambda _db, **kwargs: consommation_calls.append(kwargs),
    )

    result = insert_consommations_dataframe(object(), _consommation_dataframe(qte="1,5"))

    assert result.rows_inserted_or_updated == 1
    assert consommation_calls[0]["qte"] == Decimal("1.5")


def test_insert_consommations_dataframe_skips_empty_article(monkeypatch) -> None:
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(
        import_insertion_service.import_repository,
        "upsert_consommation",
        lambda _db, **kwargs: calls.append(kwargs),
    )

    result = insert_consommations_dataframe(object(), _consommation_dataframe(article="   "))

    assert result.rows_received == 1
    assert result.rows_inserted_or_updated == 0
    assert result.rows_skipped == 1
    assert calls == []
    assert "article is required" in result.errors[0]


def test_insert_dataframe_dispatches_based_on_import_class(monkeypatch) -> None:
    dispatches: list[str] = []

    def fake_insert_articles_dataframe(_db, _df):
        dispatches.append("articles")
        return import_insertion_service.InsertionResult(1, 1, 0)

    def fake_insert_consommations_dataframe(_db, _df):
        dispatches.append("consommations")
        return import_insertion_service.InsertionResult(1, 1, 0)

    monkeypatch.setattr(import_insertion_service, "insert_articles_dataframe", fake_insert_articles_dataframe)
    monkeypatch.setattr(import_insertion_service, "insert_consommations_dataframe", fake_insert_consommations_dataframe)

    insert_dataframe(object(), _article_dataframe(), ImportClass.articles)
    insert_dataframe(object(), _consommation_dataframe(), ImportClass.consommations)

    assert dispatches == ["articles", "consommations"]


def test_insertion_result_counts_are_correct_for_mixed_article_rows(monkeypatch) -> None:
    monkeypatch.setattr(
        import_insertion_service.import_repository,
        "get_or_create_article",
        lambda *_args, **_kwargs: FakeArticle(id_article=42),
    )
    monkeypatch.setattr(import_insertion_service.import_repository, "upsert_commercial", lambda *_args, **_kwargs: None)
    df = pd.concat([_article_dataframe(), _article_dataframe(idarticulo="bad-id")], ignore_index=True)

    result = insert_articles_dataframe(object(), df)

    assert result.rows_received == 2
    assert result.rows_inserted_or_updated == 1
    assert result.rows_skipped == 1
