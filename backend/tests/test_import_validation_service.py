import pandas as pd

from app.schemas.imports import ImportClass, ImportStatus
from app.services.import_validation_service import validate_dataframe


def _valid_articles_dataframe() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Id Articulo": ["A-1", "A-2"],
            "Articulo": ["DOLIPRANE CP 500MG (PARACETAMOL)", "ROULEAU STERILISATION 200MMX200M"],
            "Stock": [10, 20],
            "Prix": [2.5, 5.0],
            "Lot": ["L-1", "L-2"],
            "Date peremption": ["2027-01-01", "2028-01-01"],
            "DCI": ["PARACETAMOL", "Pas de Dci"],
            "Famille code": ["MED", "DM"],
            "Depot": ["CENTRAL", "CENTRAL"],
        }
    )


def _valid_consommations_dataframe() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Famille Code": [900, 900],
            "Date Consommation": ["2026-01-01", "2026-01-02"],
            "Article": ["DOLIPRANE CP 500MG", "PARALGAN CP 500MG"],
            "Qte": [5, 7],
        }
    )


def test_valid_articles_dataframe() -> None:
    response = validate_dataframe(
        _valid_articles_dataframe(),
        file_name="articles.xlsx",
        file_size_bytes=1024,
        import_class=ImportClass.articles,
    )

    assert response.is_valid is True
    assert response.summary.status == ImportStatus.success
    assert response.summary.rows_total == 2
    assert response.summary.rows_accepted == 2
    assert response.summary.rows_rejected == 0
    assert response.summary.missing_columns == []


def test_articles_dataframe_missing_required_column() -> None:
    df = _valid_articles_dataframe().drop(columns=["Prix"])

    response = validate_dataframe(
        df,
        file_name="articles.xlsx",
        file_size_bytes=1024,
        import_class=ImportClass.articles,
    )

    assert response.is_valid is False
    assert response.summary.status == ImportStatus.failed
    assert response.summary.missing_columns == ["Prix"]
    assert response.summary.rows_accepted == 0
    assert response.summary.rows_rejected == 2
    assert response.summary.errors[0].column == "Prix"


def test_articles_dataframe_allows_null_lot_and_date_peremption() -> None:
    df = _valid_articles_dataframe()
    df["Lot"] = [None, None]
    df["Date peremption"] = [None, None]

    response = validate_dataframe(
        df,
        file_name="articles.xlsx",
        file_size_bytes=1024,
        import_class=ImportClass.articles,
    )

    assert response.is_valid is True
    assert response.summary.status == ImportStatus.success


def test_articles_dataframe_detects_completely_empty_critical_column() -> None:
    df = _valid_articles_dataframe()
    df["DCI"] = [None, "   "]

    response = validate_dataframe(
        df,
        file_name="articles.xlsx",
        file_size_bytes=1024,
        import_class=ImportClass.articles,
    )

    assert response.is_valid is False
    assert response.summary.status == ImportStatus.failed
    assert response.summary.errors[0].column == "DCI"


def test_valid_consommations_dataframe() -> None:
    response = validate_dataframe(
        _valid_consommations_dataframe(),
        file_name="consommations.xlsx",
        file_size_bytes=2048,
        import_class=ImportClass.consommations,
    )

    assert response.is_valid is True
    assert response.summary.status == ImportStatus.success
    assert response.summary.required_columns == ["Famille Code", "Date Consommation", "Article", "Qte"]
    assert response.summary.rows_accepted == 2


def test_consommations_dataframe_missing_famille_code() -> None:
    df = _valid_consommations_dataframe().drop(columns=["Famille Code"])

    response = validate_dataframe(
        df,
        file_name="consommations.xlsx",
        file_size_bytes=2048,
        import_class=ImportClass.consommations,
    )

    assert response.is_valid is False
    assert response.summary.missing_columns == ["Famille Code"]
    assert response.summary.errors[0].message == "Colonne obligatoire absente: Famille Code"


def test_consommations_dataframe_missing_qte() -> None:
    df = _valid_consommations_dataframe().drop(columns=["Qte"])

    response = validate_dataframe(
        df,
        file_name="consommations.xlsx",
        file_size_bytes=2048,
        import_class=ImportClass.consommations,
    )

    assert response.is_valid is False
    assert response.summary.missing_columns == ["Qte"]
    assert response.summary.errors[0].message == "Colonne obligatoire absente: Qte"


def test_duplicates_count_is_computed() -> None:
    df = pd.concat(
        [_valid_consommations_dataframe(), _valid_consommations_dataframe().iloc[[0]]],
        ignore_index=True,
    )

    response = validate_dataframe(
        df,
        file_name="consommations.xlsx",
        file_size_bytes=2048,
        import_class=ImportClass.consommations,
    )

    assert response.summary.duplicates_count == 1


def test_empty_cells_count_counts_empty_strings_and_spaces() -> None:
    df = _valid_consommations_dataframe()
    df.loc[0, "Article"] = ""
    df.loc[1, "Article"] = "   "

    response = validate_dataframe(
        df,
        file_name="consommations.xlsx",
        file_size_bytes=2048,
        import_class=ImportClass.consommations,
    )

    assert response.summary.empty_cells_count == 2
    article_inspection = next(column for column in response.summary.columns if column.name == "Article")
    assert article_inspection.empty_count == 2
