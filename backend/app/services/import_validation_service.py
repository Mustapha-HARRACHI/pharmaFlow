from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.schemas.imports import (
    ImportAnalysisSummary,
    ImportClass,
    ImportColumnInspection,
    ImportErrorItem,
    ImportStatus,
    ImportValidationResponse,
)


COLUMN_MAP_ARTICLES = {
    "Id Articulo": "idarticulo",
    "Articulo": "articulo",
    "Stock": "stock",
    "Prix": "prix",
    "Lot": "lot",
    "Date peremption": "date_peremption",
    "DCI": "dci",
    "Famille code": "famille_code",
    "Depot": "depot",
}

COLUMN_MAP_CONSOMMATIONS = {
    "Famille Code": "famille_code",
    "Date Consommation": "date_consommation",
    "Article": "article",
    "Qte": "qte",
}

CRITICAL_COLUMNS_ARTICLES = [
    "Id Articulo",
    "Articulo",
    "Stock",
    "Prix",
    "DCI",
    "Famille code",
    "Depot",
]

CRITICAL_COLUMNS_CONSOMMATIONS = [
    "Famille Code",
    "Date Consommation",
    "Article",
    "Qte",
]

VALID_FILE_MESSAGE = "Fichier valide. Les colonnes obligatoires sont présentes."
INVALID_FILE_MESSAGE = "Fichier invalide. Certaines colonnes obligatoires sont absentes ou inutilisables."
INVALID_FORMAT_MESSAGE = "Format invalide. Seuls les fichiers .xlsx sont acceptés."
UNREADABLE_FILE_MESSAGE = "Impossible de lire le fichier Excel."


def get_required_columns(import_class: ImportClass) -> list[str]:
    if import_class == ImportClass.articles:
        return list(COLUMN_MAP_ARTICLES)

    return list(COLUMN_MAP_CONSOMMATIONS)


def get_column_map(import_class: ImportClass) -> dict[str, str]:
    if import_class == ImportClass.articles:
        return COLUMN_MAP_ARTICLES.copy()

    return COLUMN_MAP_CONSOMMATIONS.copy()


def is_xlsx_file(file_name: str) -> bool:
    return Path(file_name).suffix.lower() == ".xlsx"


def count_empty_cells(df: pd.DataFrame) -> int:
    return int(df.map(lambda value: isinstance(value, str) and value.strip() == "").sum().sum())


def build_column_inspection(
    df: pd.DataFrame,
    required_columns: list[str],
) -> list[ImportColumnInspection]:
    inspections = [
        ImportColumnInspection(
            name=str(column),
            required=str(column) in required_columns,
            present=True,
            null_count=int(df[column].isna().sum()),
            empty_count=int(df[column].map(lambda value: isinstance(value, str) and value.strip() == "").sum()),
            invalid_count=0,
        )
        for column in df.columns
    ]

    detected_columns = {str(column) for column in df.columns}
    inspections.extend(
        ImportColumnInspection(
            name=required_column,
            required=True,
            present=False,
            invalid_count=0,
        )
        for required_column in required_columns
        if required_column not in detected_columns
    )

    return inspections


def validate_dataframe(
    df: pd.DataFrame,
    *,
    file_name: str,
    file_size_bytes: int,
    import_class: ImportClass,
) -> ImportValidationResponse:
    required_columns = get_required_columns(import_class)
    detected_columns = {str(column) for column in df.columns}
    missing_columns = [column for column in required_columns if column not in detected_columns]
    critical_columns = _get_critical_columns(import_class)
    errors = [
        ImportErrorItem(column=column, message=f"Colonne obligatoire absente: {column}")
        for column in missing_columns
    ]

    for column in critical_columns:
        if column in detected_columns and _is_completely_empty(df[column]):
            errors.append(
                ImportErrorItem(
                    column=column,
                    message=f"Colonne obligatoire inutilisable car entièrement vide: {column}",
                )
            )

    is_valid = not errors
    rows_total = int(len(df))
    summary = ImportAnalysisSummary(
        file_name=file_name,
        file_size_bytes=file_size_bytes,
        import_class=import_class,
        status=ImportStatus.success if is_valid else ImportStatus.failed,
        rows_total=rows_total,
        columns_total=int(len(df.columns)),
        rows_accepted=rows_total if is_valid else 0,
        rows_rejected=0 if is_valid else rows_total,
        duplicates_count=int(df.duplicated().sum()),
        empty_cells_count=count_empty_cells(df),
        required_columns=required_columns,
        missing_columns=missing_columns,
        columns=build_column_inspection(df, required_columns),
        errors=errors,
        message=VALID_FILE_MESSAGE if is_valid else INVALID_FILE_MESSAGE,
    )

    return ImportValidationResponse(is_valid=is_valid, summary=summary)


def validate_excel_file(
    file_path: str | Path,
    *,
    import_class: ImportClass,
) -> ImportValidationResponse:
    path = Path(file_path)
    file_size_bytes = path.stat().st_size if path.exists() else 0

    if not is_xlsx_file(path.name):
        return _build_failed_file_response(
            file_name=path.name,
            file_size_bytes=file_size_bytes,
            import_class=import_class,
            message=INVALID_FORMAT_MESSAGE,
        )

    try:
        df = pd.read_excel(path)
    except Exception:
        return _build_failed_file_response(
            file_name=path.name,
            file_size_bytes=file_size_bytes,
            import_class=import_class,
            message=UNREADABLE_FILE_MESSAGE,
        )

    return validate_dataframe(
        df,
        file_name=path.name,
        file_size_bytes=file_size_bytes,
        import_class=import_class,
    )


def _get_critical_columns(import_class: ImportClass) -> list[str]:
    if import_class == ImportClass.articles:
        return CRITICAL_COLUMNS_ARTICLES

    return CRITICAL_COLUMNS_CONSOMMATIONS


def _is_completely_empty(column: pd.Series) -> bool:
    return bool(column.map(lambda value: pd.isna(value) or (isinstance(value, str) and value.strip() == "")).all())


def _build_failed_file_response(
    *,
    file_name: str,
    file_size_bytes: int,
    import_class: ImportClass,
    message: str,
) -> ImportValidationResponse:
    summary = ImportAnalysisSummary(
        file_name=file_name,
        file_size_bytes=file_size_bytes,
        import_class=import_class,
        status=ImportStatus.failed,
        rows_total=0,
        columns_total=0,
        rows_accepted=0,
        rows_rejected=0,
        errors=[ImportErrorItem(message=message)],
        message=message,
    )

    return ImportValidationResponse(is_valid=False, summary=summary)
