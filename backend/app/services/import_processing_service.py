from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from numbers import Number

import pandas as pd

from app.schemas.imports import ImportClass
from app.utils.article_normalization import (
    build_new_article_name,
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

    if isinstance(value, Number) and not isinstance(value, bool):
        parsed_date = pd.to_datetime(value, unit="D", origin="1899-12-30", errors="coerce")
        if pd.isna(parsed_date):
            return None

        return parsed_date.date()

    parsed_date = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed_date):
        return None

    return parsed_date.date()


def process_articles_dataframe(df: pd.DataFrame) -> ProcessingResult:
    processed_df = df.copy()
    rows_before = int(len(processed_df))

    processed_df["articulo"] = processed_df["articulo"].map(clean_commercial_articulo)
    processed_df["nomenclature"] = processed_df.apply(
        lambda row: build_new_article_name(row["articulo"], row["famille_code"]),
        axis=1,
    )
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

    processed_df["article"] = processed_df.apply(
        lambda row: build_new_article_name(row["article"], row["famille_code"]),
        axis=1,
    )
    processed_df["date_consommation"] = processed_df["date_consommation"].map(to_python_date_or_none)
    processed_df["qte"] = processed_df["qte"].map(_to_decimal_or_original)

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


def _to_decimal_or_original(value: object) -> object:
    if pd.isna(value):
        return value

    try:
        return Decimal(str(value).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        return value
