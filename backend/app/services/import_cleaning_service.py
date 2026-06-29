from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

import pandas as pd

from app.schemas.imports import ImportClass
from app.services.import_processing_service import to_python_date_or_none
from app.services.import_validation_service import get_column_map


AUTHORIZED_DEPOTS = {
    2,
    25,
    26,
    27,
    30,
    31,
    32,
    33,
    34,
    35,
    36,
    37,
    38,
    39,
    40,
    41,
    42,
    43,
    44,
    45,
    48,
    49,
    50,
    59,
    76,
}

AUTHORIZED_FAMILY_CODES = {
    900,
    901,
    902,
    903,
    904,
    905,
    906,
    907,
    908,
    909,
    910,
    920,
}

MIN_EXPIRY_DATE = pd.Timestamp("2026-04-21")
SUSPICIOUSLY_LOW_PRICE_THRESHOLD = 0.1


@dataclass(frozen=True)
class CleaningResult:
    dataframe: pd.DataFrame
    rows_before: int
    rows_after: int
    rows_removed: int
    removed_by_rule: dict[str, int]


def rename_import_columns(
    df: pd.DataFrame,
    import_class: ImportClass,
) -> pd.DataFrame:
    return df.copy().rename(columns=get_column_map(import_class))


def clean_articles_dataframe(df: pd.DataFrame) -> CleaningResult:
    working_df = rename_import_columns(df, ImportClass.articles)
    rows_before = int(len(working_df))

    depot = pd.to_numeric(working_df["depot"], errors="coerce")
    famille_code = pd.to_numeric(working_df["famille_code"], errors="coerce")
    stock = pd.to_numeric(working_df["stock"], errors="coerce")
    raw_prix = working_df["prix"]
    prix = pd.to_numeric(working_df["prix"], errors="coerce")
    date_peremption = pd.to_datetime(working_df["date_peremption"], errors="coerce")

    valid_depot = depot.isin(AUTHORIZED_DEPOTS)
    valid_famille_code = famille_code.isin(AUTHORIZED_FAMILY_CODES)
    valid_stock = stock.notna() & (stock >= 0)
    valid_prix = prix > 0
    valid_date_peremption = date_peremption.isna() | (date_peremption >= MIN_EXPIRY_DATE)
    prix_null_or_empty = _is_null_or_empty(raw_prix)
    prix_zero_or_negative = prix.notna() & (prix <= 0)
    prix_positive_but_suspiciously_low = (prix > 0) & (prix < SUSPICIOUSLY_LOW_PRICE_THRESHOLD)

    working_df["depot"] = depot
    working_df["famille_code"] = famille_code
    working_df["stock"] = stock
    working_df["prix"] = prix
    working_df["date_peremption"] = date_peremption

    keep_mask = valid_depot & valid_famille_code & valid_stock & valid_prix & valid_date_peremption
    filtered_df = working_df.loc[keep_mask].copy()
    duplicate_idarticulo_count = int(filtered_df.duplicated(subset=["idarticulo"], keep="last").sum())
    cleaned_df = filtered_df.drop_duplicates(subset=["idarticulo"], keep="last").copy()

    return CleaningResult(
        dataframe=cleaned_df,
        rows_before=rows_before,
        rows_after=int(len(cleaned_df)),
        rows_removed=int(rows_before - len(cleaned_df)),
        removed_by_rule={
            "invalid_depot": int((~valid_depot).sum()),
            "invalid_famille_code": int((~valid_famille_code).sum()),
            "invalid_stock": int((~valid_stock).sum()),
            "invalid_prix": int((~valid_prix).sum()),
            "prix_null_or_empty": int(prix_null_or_empty.sum()),
            "prix_zero_or_negative": int(prix_zero_or_negative.sum()),
            "prix_positive_but_suspiciously_low": int(prix_positive_but_suspiciously_low.sum()),
            "invalid_date_peremption": int((~valid_date_peremption).sum()),
            "duplicate_idarticulo": duplicate_idarticulo_count,
        },
    )


def clean_consommations_dataframe(df: pd.DataFrame) -> CleaningResult:
    working_df = rename_import_columns(df, ImportClass.consommations)
    rows_before = int(len(working_df))

    famille_code = working_df["famille_code"].map(_to_int_or_none)
    article = working_df["article"].map(_to_required_text_or_none)
    qte = working_df["qte"].map(_to_decimal_or_none)
    date_consommation = working_df["date_consommation"].map(to_python_date_or_none)

    valid_famille_code = famille_code.notna()
    valid_article = article.notna()
    valid_qte = qte.notna()
    negative_qte = qte.notna() & (qte < 0)
    valid_date_consommation = date_consommation.notna()

    working_df["famille_code"] = famille_code
    working_df["article"] = article
    working_df["qte"] = qte
    working_df["date_consommation"] = date_consommation

    keep_mask = valid_famille_code & valid_article & valid_qte & ~negative_qte & valid_date_consommation
    cleaned_df = working_df.loc[keep_mask].copy()

    return CleaningResult(
        dataframe=cleaned_df,
        rows_before=rows_before,
        rows_after=int(len(cleaned_df)),
        rows_removed=int(rows_before - len(cleaned_df)),
        removed_by_rule={
            "invalid_famille_code": int((~valid_famille_code).sum()),
            "missing_article": int((~valid_article).sum()),
            "invalid_qte": int((~valid_qte).sum()),
            "negative_qte": int(negative_qte.sum()),
            "invalid_date_consommation": int((~valid_date_consommation).sum()),
        },
    )


def clean_dataframe(
    df: pd.DataFrame,
    import_class: ImportClass,
) -> CleaningResult:
    if import_class == ImportClass.articles:
        return clean_articles_dataframe(df)

    return clean_consommations_dataframe(df)


def _is_null_or_empty(series: pd.Series) -> pd.Series:
    return series.isna() | series.astype(str).str.strip().eq("")


def _to_required_text_or_none(value: object) -> str | None:
    if pd.isna(value):
        return None

    text = str(value).strip()
    return text or None


def _to_int_or_none(value: object) -> int | None:
    if pd.isna(value):
        return None

    try:
        number = Decimal(str(value).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        return None

    if number != number.to_integral_value():
        return None

    return int(number)


def _to_decimal_or_none(value: object) -> Decimal | None:
    if pd.isna(value):
        return None

    text = str(value).strip().replace(",", ".")
    if not text:
        return None

    try:
        return Decimal(text)
    except (InvalidOperation, ValueError):
        return None
