from datetime import date
from decimal import Decimal

import pandas as pd

from app.schemas.imports import ImportClass
from app.services.import_aggregation_service import aggregate_dataframe


def _consommation_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "famille_code": 900,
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
    assert result.dataframe.iloc[0]["qte"] == Decimal("15")


def test_does_not_aggregate_same_article_with_different_dates() -> None:
    df = pd.DataFrame(
        [
            _consommation_row(date_consommation=date(2026, 1, 1), qte=10),
            _consommation_row(date_consommation=date(2026, 1, 2), qte=5),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.consommations)

    assert result.rows_after == 2
    assert result.dataframe["qte"].tolist() == [Decimal("10"), Decimal("5")]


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


def test_does_not_aggregate_same_article_and_date_with_different_famille_code() -> None:
    df = pd.DataFrame(
        [
            _consommation_row(famille_code=900, qte=10),
            _consommation_row(famille_code=901, qte=5),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.consommations)

    assert result.rows_after == 2
    assert result.dataframe["famille_code"].tolist() == [900, 901]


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
    assert result.dataframe.iloc[0]["qte"] == Decimal("15")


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
    assert result.dataframe.iloc[0]["qte"] == Decimal("15")


def test_keeps_different_numeric_excel_serial_dates_as_separate_groups() -> None:
    df = pd.DataFrame(
        [
            _consommation_row(date_consommation=45078, qte=10),
            _consommation_row(date_consommation=45762, qte=5),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.consommations)

    assert result.rows_after == 2
    assert result.dataframe["date_consommation"].tolist() == [
        date(2023, 6, 1),
        date(2025, 4, 15),
    ]


def test_converts_qte_numeric_strings_before_summing() -> None:
    df = pd.DataFrame(
        [
            _consommation_row(qte="10"),
            _consommation_row(qte="5"),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.consommations)

    assert result.rows_after == 1
    assert result.dataframe.iloc[0]["qte"] == Decimal("15")


def test_negative_row_is_ignored_instead_of_subtracted() -> None:
    df = pd.DataFrame(
        [
            _consommation_row(qte=10),
            _consommation_row(qte=-3),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.consommations)

    assert result.rows_after == 1
    assert result.rejected_groups == 0
    assert result.returns_processed == 0
    assert result.negative_rows_ignored == 1
    assert result.dataframe.iloc[0]["qte"] == Decimal("10")


def test_negative_larger_than_positive_no_longer_rejects_group() -> None:
    df = pd.DataFrame(
        [
            _consommation_row(qte=5),
            _consommation_row(qte=-8),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.consommations)

    assert result.rows_after == 1
    assert result.rejected_groups == 0
    assert result.negative_rows_ignored == 1
    assert result.dataframe.iloc[0]["qte"] == Decimal("5")


def test_only_negative_quantities_produce_no_aggregated_row() -> None:
    result = aggregate_dataframe(pd.DataFrame([_consommation_row(qte=-1)]), ImportClass.consommations)

    assert result.rows_after == 0
    assert result.rejected_groups == 0
    assert result.negative_rows_ignored == 1


def test_negative_ignored_then_positive_duplicates_are_aggregated() -> None:
    df = pd.DataFrame(
        [
            _consommation_row(qte=10),
            _consommation_row(qte=5),
            _consommation_row(qte=-3),
        ]
    )

    result = aggregate_dataframe(df, ImportClass.consommations)

    assert result.rows_after == 1
    assert result.rows_aggregated == 1
    assert result.negative_rows_ignored == 1
    assert result.dataframe.iloc[0]["qte"] == Decimal("15")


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
