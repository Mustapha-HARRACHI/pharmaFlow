import pandas as pd
from datetime import date

from app.schemas.imports import ImportClass
from app.services.import_cleaning_service import clean_dataframe


def _article_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "Id Articulo": "A-1",
        "Articulo": "DOLIPRANE CP 500MG (PARACETAMOL)",
        "Stock": 10,
        "Prix": 2.5,
        "Lot": "L-1",
        "Date peremption": "2026-04-21",
        "DCI": "PARACETAMOL",
        "Famille code": 900,
        "Depot": 2,
    }
    row.update(overrides)
    return row


def _consommation_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "Famille Code": 900,
        "Date Consommation": "2026-04-21",
        "Article": "DOLIPRANE CP 500MG",
        "Qte": 5,
    }
    row.update(overrides)
    return row


def test_articles_cleaning_keeps_valid_medicine_row() -> None:
    result = clean_dataframe(pd.DataFrame([_article_row()]), ImportClass.articles)

    assert result.rows_before == 1
    assert result.rows_after == 1
    assert result.rows_removed == 0


def test_articles_cleaning_removes_invalid_depot() -> None:
    result = clean_dataframe(pd.DataFrame([_article_row(Depot=999)]), ImportClass.articles)

    assert result.rows_after == 0
    assert result.rows_removed == 1
    assert result.removed_by_rule["invalid_depot"] == 1


def test_articles_cleaning_removes_invalid_family_code() -> None:
    result = clean_dataframe(pd.DataFrame([_article_row(**{"Famille code": 100})]), ImportClass.articles)

    assert result.rows_after == 0
    assert result.removed_by_rule["invalid_famille_code"] == 1


def test_articles_cleaning_rejects_only_negative_or_invalid_stock() -> None:
    result = clean_dataframe(
        pd.DataFrame(
            [
                _article_row(**{"Id Articulo": "A-NEG", "Stock": -1}),
                _article_row(**{"Id Articulo": "A-ZERO", "Stock": 0}),
                _article_row(**{"Id Articulo": "A-POS", "Stock": 1}),
            ]
        ),
        ImportClass.articles,
    )

    assert result.rows_after == 2
    assert result.removed_by_rule["invalid_stock"] == 1
    assert result.dataframe["idarticulo"].tolist() == ["A-ZERO", "A-POS"]


def test_articles_cleaning_removes_prix_less_than_or_equal_to_zero() -> None:
    result = clean_dataframe(pd.DataFrame([_article_row(Prix=0)]), ImportClass.articles)

    assert result.rows_after == 0
    assert result.removed_by_rule["invalid_prix"] == 1
    assert result.removed_by_rule["prix_zero_or_negative"] == 1


def test_articles_cleaning_removes_blank_prix() -> None:
    result = clean_dataframe(pd.DataFrame([_article_row(Prix="")]), ImportClass.articles)

    assert result.rows_after == 0
    assert result.removed_by_rule["invalid_prix"] == 1
    assert result.removed_by_rule["prix_null_or_empty"] == 1


def test_articles_cleaning_keeps_suspiciously_low_positive_prix() -> None:
    result = clean_dataframe(pd.DataFrame([_article_row(Prix=0.01)]), ImportClass.articles)

    assert result.rows_after == 1
    assert result.rows_removed == 0
    assert result.removed_by_rule["invalid_prix"] == 0
    assert result.removed_by_rule["prix_positive_but_suspiciously_low"] == 1


def test_articles_cleaning_keeps_null_date_peremption() -> None:
    result = clean_dataframe(pd.DataFrame([_article_row(**{"Date peremption": None})]), ImportClass.articles)

    assert result.rows_after == 1
    assert pd.isna(result.dataframe.iloc[0]["date_peremption"])


def test_articles_cleaning_removes_date_peremption_before_minimum() -> None:
    result = clean_dataframe(pd.DataFrame([_article_row(**{"Date peremption": "2009-01-20"})]), ImportClass.articles)

    assert result.rows_after == 0
    assert result.removed_by_rule["invalid_date_peremption"] == 1


def test_articles_cleaning_keeps_date_peremption_after_minimum() -> None:
    result = clean_dataframe(pd.DataFrame([_article_row(**{"Date peremption": "2026-04-22"})]), ImportClass.articles)

    assert result.rows_after == 1


def test_articles_cleaning_duplicate_idarticulo_keeps_last_occurrence() -> None:
    result = clean_dataframe(
        pd.DataFrame(
            [
                _article_row(**{"Id Articulo": "A-1", "Articulo": "ANCIEN ARTICLE", "Stock": 5}),
                _article_row(**{"Id Articulo": "A-1", "Articulo": "DERNIER ARTICLE", "Stock": 15}),
            ]
        ),
        ImportClass.articles,
    )

    assert result.rows_before == 2
    assert result.rows_after == 1
    assert result.rows_removed == 1
    assert result.removed_by_rule["duplicate_idarticulo"] == 1
    assert result.dataframe.iloc[0]["articulo"] == "DERNIER ARTICLE"
    assert result.dataframe.iloc[0]["stock"] == 15


def test_consommations_cleaning_keeps_valid_row() -> None:
    result = clean_dataframe(pd.DataFrame([_consommation_row()]), ImportClass.consommations)

    assert result.rows_after == 1
    assert result.rows_removed == 0


def test_consommations_cleaning_accepts_decimal_zero_and_ignores_negative_qte() -> None:
    result = clean_dataframe(
        pd.DataFrame(
            [
                _consommation_row(Qte="0.3"),
                _consommation_row(Qte="12.5"),
                _consommation_row(Qte="1,5"),
                _consommation_row(Qte=0),
                _consommation_row(Qte=-3),
            ]
        ),
        ImportClass.consommations,
    )

    assert result.rows_after == 4
    assert result.rows_removed == 1
    assert result.removed_by_rule["negative_qte"] == 1
    assert str(result.dataframe.iloc[2]["qte"]) == "1.5"
    assert all(value >= 0 for value in result.dataframe["qte"])


def test_consommations_cleaning_parses_numeric_excel_serial_date() -> None:
    result = clean_dataframe(
        pd.DataFrame([_consommation_row(**{"Date Consommation": 45078})]),
        ImportClass.consommations,
    )

    parsed_date = result.dataframe.iloc[0]["date_consommation"]

    assert result.rows_after == 1
    assert parsed_date == date(2023, 6, 1)
    assert parsed_date != date(1970, 1, 1)


def test_consommations_cleaning_keeps_text_and_timestamp_dates() -> None:
    result = clean_dataframe(
        pd.DataFrame(
            [
                _consommation_row(**{"Date Consommation": "2025-01-01"}),
                _consommation_row(**{"Date Consommation": "01/01/2025"}),
                _consommation_row(**{"Date Consommation": pd.Timestamp("2025-01-02")}),
            ]
        ),
        ImportClass.consommations,
    )

    assert result.rows_after == 3
    assert result.dataframe["date_consommation"].tolist() == [
        date(2025, 1, 1),
        date(2025, 1, 1),
        date(2025, 1, 2),
    ]


def test_consommations_cleaning_removes_invalid_required_fields() -> None:
    result = clean_dataframe(
        pd.DataFrame(
            [
                _consommation_row(**{"Famille Code": ""}),
                _consommation_row(Article=" "),
                _consommation_row(Qte="bad"),
                _consommation_row(**{"Date Consommation": "bad-date"}),
            ]
        ),
        ImportClass.consommations,
    )

    assert result.rows_after == 0
    assert result.rows_removed == 4
    assert result.removed_by_rule["invalid_famille_code"] == 1
    assert result.removed_by_rule["missing_article"] == 1
    assert result.removed_by_rule["invalid_qte"] == 1
    assert result.removed_by_rule["invalid_date_consommation"] == 1


def test_cleaned_dataframes_use_internal_column_names() -> None:
    article_result = clean_dataframe(pd.DataFrame([_article_row()]), ImportClass.articles)
    consommation_result = clean_dataframe(pd.DataFrame([_consommation_row()]), ImportClass.consommations)

    assert {"idarticulo", "articulo", "date_peremption", "famille_code"}.issubset(article_result.dataframe.columns)
    assert {"famille_code", "article", "date_consommation", "qte"}.issubset(consommation_result.dataframe.columns)
