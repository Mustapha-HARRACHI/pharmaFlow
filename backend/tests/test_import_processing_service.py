from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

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
        "famille_code": 900,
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


@pytest.mark.parametrize(
    ("article", "expected_nomenclature"),
    [
        ("MOPRAL 20MG GELULE (OMEPRAZOLE)", "OMEPRAZOLE GELULE 20MG"),
        ("CIPROXINE 100MG INJ (CIPROFLOXACINE)", "CIPROFLOXACINE INJ 100MG"),
    ],
)
def test_article_import_uses_safer_nomenclature_and_keeps_articulo(
    article: str,
    expected_nomenclature: str,
) -> None:
    result = process_dataframe(pd.DataFrame([_article_row(articulo=article)]), ImportClass.articles)
    row = result.dataframe.iloc[0]

    assert row["articulo"] == article
    assert row["nomenclature"] == expected_nomenclature


@pytest.mark.parametrize(
    "article",
    [
        "PACEMAKER DOUBLE CHAMBRE A 2 SONDES A VIS ET DE... (ABBOTT)",
        "DAPI COUNTERSTAIN (0.1UG/ML) 1ML",
    ],
)
def test_article_import_keeps_device_and_reagent_nomenclature_unchanged(article: str) -> None:
    result = process_dataframe(pd.DataFrame([_article_row(articulo=article, dci="Pas de Dci")]), ImportClass.articles)
    row = result.dataframe.iloc[0]

    assert row["articulo"] == article
    assert row["nomenclature"] == article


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


def test_article_import_uses_famille_code_for_new_article_name() -> None:
    medication = _article_row(
        idarticulo="A-1",
        articulo="HALDOL 30MG/15ML GTTES BUV (HALOPERIDOL)",
        famille_code=900,
    )
    device = _article_row(
        idarticulo="A-2",
        articulo="NYLON_2/0_CT 3/8 24MM_75CM (POLYAMIDE)",
        famille_code=901,
        dci="Pas de Dci",
    )

    result = process_dataframe(pd.DataFrame([medication, device]), ImportClass.articles)

    assert result.dataframe["nomenclature"].tolist() == [
        "HALOPERIDOL GOUTTES BUV 30MG/15ML",
        "NYLON_2/0_CT 3/8 24MM_75CM (POLYAMIDE)",
    ]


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


@pytest.mark.parametrize(
    ("article", "expected"),
    [
        ("DOLIPRANE CP 500MG (PARACETAMOL)", "PARACETAMOL CP 500MG"),
        (
            "PACEMAKER DOUBLE CHAMBRE A 2 SONDES A VIS ET DE... (ABBOTT)",
            "PACEMAKER DOUBLE CHAMBRE A 2 SONDES A VIS ET DE... (ABBOTT)",
        ),
        ("DAPI COUNTERSTAIN (0.1UG/ML) 1ML", "DAPI COUNTERSTAIN (0.1UG/ML) 1ML"),
    ],
)
def test_consommation_import_uses_safer_article_normalization(article: str, expected: str) -> None:
    result = process_dataframe(pd.DataFrame([_consommation_row(article=article)]), ImportClass.consommations)

    assert result.dataframe.iloc[0]["article"] == expected


def test_consommation_import_uses_famille_code_for_new_article_name() -> None:
    medication = _consommation_row(
        famille_code=900,
        article="HALDOL 30MG/15ML GTTES BUV (HALOPERIDOL)",
    )
    device = _consommation_row(
        famille_code=901,
        article="NYLON_2/0_CT 3/8 24MM_75CM (POLYAMIDE)",
    )

    result = process_dataframe(pd.DataFrame([medication, device]), ImportClass.consommations)

    assert result.dataframe["article"].tolist() == [
        "HALOPERIDOL GOUTTES BUV 30MG/15ML",
        "NYLON_2/0_CT 3/8 24MM_75CM (POLYAMIDE)",
    ]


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
    assert result.dataframe["qte"].tolist() == [Decimal("5"), Decimal("7")]
