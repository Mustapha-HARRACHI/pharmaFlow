from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from app.schemas.imports import ImportClass
from app.utils.article_normalization import (
    build_article_nomenclature,
    clean_commercial_articulo,
    normalize_text,
)


NO_DCI_VALUE = "Pas de Dci"


@dataclass(frozen=True)
class ProcessingResult:
    dataframe: pd.DataFrame
    rows_before: int
    rows_after: int


def normalize_dci_value(value: object) -> str:
    normalized_value = normalize_text(value)
    if not normalized_value or normalized_value == "PAS DE DCI":
        return NO_DCI_VALUE

    return str(value).strip().lower()


def to_python_date_or_none(value: object) -> date | None:
    if pd.isna(value):
        return None

    parsed_date = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed_date):
        return None

    return parsed_date.date()


def process_articles_dataframe(df: pd.DataFrame) -> ProcessingResult:
    processed_df = df.copy()
    rows_before = int(len(processed_df))

    processed_df["articulo"] = processed_df["articulo"].map(clean_commercial_articulo)
    processed_df["nomenclature"] = processed_df["articulo"].map(build_article_nomenclature)
    processed_df["dci"] = processed_df["dci"].map(normalize_dci_value)
    processed_df["date_peremption"] = processed_df["date_peremption"].map(to_python_date_or_none)

    return ProcessingResult(
        dataframe=processed_df,
        rows_before=rows_before,
        rows_after=int(len(processed_df)),
    )


def process_consommations_dataframe(df: pd.DataFrame) -> ProcessingResult:
    processed_df = df.copy()
    rows_before = int(len(processed_df))

    processed_df["article"] = processed_df["article"].map(build_article_nomenclature)
    processed_df["date_consommation"] = processed_df["date_consommation"].map(to_python_date_or_none)
    processed_df["qte"] = pd.to_numeric(processed_df["qte"], errors="coerce")

    return ProcessingResult(
        dataframe=processed_df,
        rows_before=rows_before,
        rows_after=int(len(processed_df)),
    )


def process_dataframe(
    df: pd.DataFrame,
    import_class: ImportClass,
) -> ProcessingResult:
    if import_class == ImportClass.articles:
        return process_articles_dataframe(df)

    return process_consommations_dataframe(df)
