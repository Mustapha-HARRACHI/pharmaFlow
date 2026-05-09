from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd

from app.schemas.imports import ImportErrorSample, MissingValuesSummary

CANONICAL_COLUMNS = [
    "code_dci",
    "dci",
    "numero",
    "fecha",
    "idarticulo",
    "familia",
    "grupo",
    "subgrupo",
    "article",
    "qte",
    "service",
]

COLUMN_ALIASES = {
    "code_dci": ["code dci", "code_dci", "code dci ", "code d.c.i"],
    "dci": ["dci"],
    "numero": ["numero", "n numero", "num", "document number"],
    "fecha": ["fecha", "date", "date permp", "date 1er entree"],
    "idarticulo": ["idarticulo", "id articulo", "article id"],
    "familia": ["familia", "family", "family code"],
    "grupo": ["grupo", "group", "group code"],
    "subgrupo": ["subgrupo", "sub group", "subgroup", "subgroup code"],
    "article": ["article", "article name"],
    "qte": ["qte", "qté", "quantity", "qty", "stock"],
    "service": ["service", "depot", "service name"],
}


def normalize_column_name(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"[^\w]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def canonical_column_mapping(columns: list[str]) -> dict[str, str]:
    normalized_to_original = {normalize_column_name(col): col for col in columns}
    mapping: dict[str, str] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            normalized_alias = normalize_column_name(alias)
            if normalized_alias in normalized_to_original:
                mapping[canonical] = normalized_to_original[normalized_alias]
                break
    return mapping


def as_string_or_none(value: Any) -> str | None:
    if value is None:
        return None
    if pd.isna(value):
        return None
    text = str(value).strip()
    return text if text else None


def parse_fecha(value: Any) -> tuple[datetime | None, bool]:
    text = as_string_or_none(value)
    if text is None:
        return None, False
    parsed = pd.to_datetime(text, errors="coerce", dayfirst=True, utc=False)
    if pd.isna(parsed):
        return None, True
    if isinstance(parsed, pd.Timestamp):
        return parsed.to_pydatetime(), False
    return None, True


def parse_quantity(value: Any) -> tuple[Decimal | None, bool]:
    text = as_string_or_none(value)
    if text is None:
        return None, False
    normalized = text.replace(" ", "").replace(",", ".")
    try:
        return Decimal(normalized), False
    except (InvalidOperation, ValueError):
        return None, True


def build_missing_values_summary(df: pd.DataFrame) -> tuple[int, list[MissingValuesSummary]]:
    per_column: list[MissingValuesSummary] = []
    total = 0
    for column in df.columns:
        count = int(df[column].isna().sum())
        total += count
        per_column.append(MissingValuesSummary(column=str(column), missing_count=count))
    return total, per_column


def row_error_sample(row_index: int, reason: str, raw_values: dict[str, Any]) -> ImportErrorSample:
    cleaned_raw = {key: as_string_or_none(value) for key, value in raw_values.items()}
    return ImportErrorSample(row_index=row_index, reason=reason, raw_values=cleaned_raw)
