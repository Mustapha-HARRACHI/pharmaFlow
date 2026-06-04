from datetime import date

import pandas as pd

from app.schemas.imports import ImportClass
from app.services.import_aggregation_service import aggregate_dataframe


def _consommation_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "article": "PARACETAMOL CP 500MG",
        "date_consommation": date(2026, 1, 1),
        "qte": 10,
    }
    row.update(overrides)
    return row


def _article_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "idarticulo": "A-1",
        "articulo": "DOLIPRANE CP 500MG (PARACETAMOL)",
        "stock": 10,
        "prix": 2.5,
        "lot": "L-1",
        "date_peremption": date(2027, 1, 1),
        "dci": "paracetamol",
        "famille_code": 900,
        "depot": 2,
        "nomenclature": "PARACETAMOL CP 500MG",
    }
    row.update(overrides)
    return row


def test_aggregates_same_article_and_same_date() -> None:
    df = pd.DataFrame(
        [
            _consommation_row(qte=10),
            _consommation_row(qte=5),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.consommations)

    assert result.rows_after == 1
    assert result.dataframe.iloc[0]["qte"] == 15


def test_does_not_aggregate_same_article_with_different_dates() -> None:
    df = pd.DataFrame(
        [
            _consommation_row(date_consommation=date(2026, 1, 1), qte=10),
            _consommation_row(date_consommation=date(2026, 1, 2), qte=5),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.consommations)

    assert result.rows_after == 2
    assert result.dataframe["qte"].tolist() == [10, 5]


def test_does_not_aggregate_different_articles_with_same_date() -> None:
    df = pd.DataFrame(
        [
            _consommation_row(article="PARACETAMOL CP 500MG", qte=10),
            _consommation_row(article="IBUPROFENE CP 400MG", qte=5),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.consommations)

    assert result.rows_after == 2
    assert result.dataframe["article"].tolist() == ["IBUPROFENE CP 400MG", "PARACETAMOL CP 500MG"]


def test_strips_article_before_grouping() -> None:
    df = pd.DataFrame(
        [
            _consommation_row(article=" PARACETAMOL CP 500MG ", qte=10),
            _consommation_row(article="PARACETAMOL CP 500MG", qte=5),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.consommations)

    assert result.rows_after == 1
    assert result.dataframe.iloc[0]["article"] == "PARACETAMOL CP 500MG"
    assert result.dataframe.iloc[0]["qte"] == 15


def test_converts_date_with_time_to_date_before_grouping() -> None:
    df = pd.DataFrame(
        [
            _consommation_row(date_consommation="2026-01-01 08:30:00", qte=10),
            _consommation_row(date_consommation=date(2026, 1, 1), qte=5),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.consommations)

    assert result.rows_after == 1
    assert result.dataframe.iloc[0]["date_consommation"] == date(2026, 1, 1)
    assert result.dataframe.iloc[0]["qte"] == 15


def test_converts_qte_numeric_strings_before_summing() -> None:
    df = pd.DataFrame(
        [
            _consommation_row(qte="10"),
            _consommation_row(qte="5"),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.consommations)

    assert result.rows_after == 1
    assert result.dataframe.iloc[0]["qte"] == 15


def test_article_aggregation_is_noop() -> None:
    df = pd.DataFrame(
        [
            _article_row(idarticulo="A-1"),
            _article_row(idarticulo="A-2", articulo="PARALGAN CP 500MG (PARACETAMOL)"),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.articles)

    assert result.rows_before == 2
    assert result.rows_after == 2
    assert result.rows_aggregated == 0
    pd.testing.assert_frame_equal(result.dataframe, df)


def test_rows_before_rows_after_and_rows_aggregated_are_correct() -> None:
    df = pd.DataFrame(
        [
            _consommation_row(qte=10),
            _consommation_row(qte=5),
            _consommation_row(article="IBUPROFENE CP 400MG", qte=3),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.consommations)

    assert result.rows_before == 3
    assert result.rows_after == 2
    assert result.rows_aggregated == 1
