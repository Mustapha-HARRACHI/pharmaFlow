from datetime import date

import pandas as pd

from app.schemas.imports import ImportClass
from app.services.import_processing_service import process_dataframe


def _article_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "idarticulo": "A-1",
        "articulo": "DOLIPRANE CP 500MG (PARACETAMOL)",
        "stock": 10,
        "prix": 2.5,
        "lot": "L-1",
        "date_peremption": pd.Timestamp("2027-01-01"),
        "dci": "PARACETAMOL",
        "famille_code": 900,
        "depot": 2,
    }
    row.update(overrides)
    return row


def _consommation_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "article": "DOLIPRANE CP 500MG (PARACETAMOL)",
        "date_consommation": "2026-04-21 14:35:00",
        "qte": "5",
    }
    row.update(overrides)
    return row


def test_article_medication_builds_nomenclature_and_keeps_commercial_articulo() -> None:
    result = process_dataframe(pd.DataFrame([_article_row()]), ImportClass.articles)
    row = result.dataframe.iloc[0]

    assert row["articulo"] == "DOLIPRANE CP 500MG (PARACETAMOL)"
    assert row["nomenclature"] == "PARACETAMOL CP 500MG"
    assert row["dci"] == "paracetamol"


def test_two_commercial_medication_names_share_nomenclature_but_keep_articulo() -> None:
    df = pd.DataFrame(
        [
            _article_row(articulo="DOLIPRANE CP 500MG (PARACETAMOL)"),
            _article_row(idarticulo="A-2", articulo="PARALGAN CP 500MG (PARACETAMOL)"),
        ]
    )

    result = process_dataframe(df, ImportClass.articles)

    assert result.dataframe["nomenclature"].tolist() == ["PARACETAMOL CP 500MG", "PARACETAMOL CP 500MG"]
    assert result.dataframe["articulo"].tolist() == [
        "DOLIPRANE CP 500MG (PARACETAMOL)",
        "PARALGAN CP 500MG (PARACETAMOL)",
    ]


def test_device_without_dci_parentheses_keeps_original_nomenclature_and_pas_de_dci() -> None:
    result = process_dataframe(
        pd.DataFrame(
            [
                _article_row(
                    articulo="ROULEAU  STERILISATION 200MMX200M",
                    dci="Pas de Dci",
                )
            ]
        ),
        ImportClass.articles,
    )
    row = result.dataframe.iloc[0]

    assert row["nomenclature"] == "ROULEAU STERILISATION 200MMX200M"
    assert row["dci"] == "Pas de Dci"


def test_article_without_parentheses_does_not_force_reconstruction() -> None:
    result = process_dataframe(
        pd.DataFrame([_article_row(articulo="DOLIPRANE CP 500MG")]),
        ImportClass.articles,
    )

    assert result.dataframe.iloc[0]["nomenclature"] == "DOLIPRANE CP 500MG"


def test_date_peremption_valid_date_becomes_python_date() -> None:
    result = process_dataframe(
        pd.DataFrame([_article_row(date_peremption="2027-05-12 08:30:00")]),
        ImportClass.articles,
    )

    assert result.dataframe.iloc[0]["date_peremption"] == date(2027, 5, 12)


def test_date_peremption_null_becomes_none() -> None:
    result = process_dataframe(
        pd.DataFrame([_article_row(date_peremption=pd.NaT)]),
        ImportClass.articles,
    )

    assert result.dataframe.iloc[0]["date_peremption"] is None


def test_consommation_medication_article_with_dci_parentheses_becomes_nomenclature() -> None:
    result = process_dataframe(pd.DataFrame([_consommation_row()]), ImportClass.consommations)

    assert result.dataframe.iloc[0]["article"] == "PARACETAMOL CP 500MG"


def test_consommation_article_without_parentheses_remains_normalized_original() -> None:
    result = process_dataframe(
        pd.DataFrame([_consommation_row(article="ROULEAU  STERILISATION 200MMX200M")]),
        ImportClass.consommations,
    )

    assert result.dataframe.iloc[0]["article"] == "ROULEAU STERILISATION 200MMX200M"


def test_consommation_date_with_time_becomes_python_date_only() -> None:
    result = process_dataframe(pd.DataFrame([_consommation_row()]), ImportClass.consommations)

    assert result.dataframe.iloc[0]["date_consommation"] == date(2026, 4, 21)


def test_processing_does_not_aggregate_rows() -> None:
    df = pd.DataFrame([_consommation_row(), _consommation_row(qte="7")])

    result = process_dataframe(df, ImportClass.consommations)

    assert result.rows_before == 2
    assert result.rows_after == 2
    assert result.dataframe["qte"].tolist() == [5, 7]
