from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd

PARENTHESIS_CONTENT_PATTERN = re.compile(r"\(([^)]+)\)")
DOSAGE_PATTERN = re.compile(
    r"""
        \b
        \d+(?:[.,]\d+)?
        \s*
        (?:MG|G|MCG|MICROG|UG|ML|UI|IU|MUI|MMOL|%)
        (?:
            /
            \d*(?:[.,]\d+)?
            \s*
            (?:MG|G|MCG|MICROG|UG|ML|UI|IU|MUI|MMOL|%)?
        )*
        \b
    """,
    flags=re.IGNORECASE | re.VERBOSE,
)
FORM_PATTERNS: tuple[str, ...] = (
    "SUSP BUV",
    "GOUTTES BUV",
    "GTTES BUV",
    "SACHETS-DOSE",
    "CAPS MOLLE",
    "PULV NASALE",
    "SOL PR INH",
    "SER INJ",
    "CP GR",
    "CP EFF",
    "CP ENR",
    "COLLYRE",
    "GELULE",
    "SACHET",
    "SIROP",
    "CREME",
    "SPRAY",
    "OVULE",
    "INHALATION",
    "COLLUTOIRE",
    "LAVEMENT",
    "MICROLAVEMENT",
    "PERF",
    "CARTOUCHE",
    "STYLO",
    "AMP",
    "INJ",
    "CP",
    "PDE",
    "GEL",
)
FORM_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(form) for form in FORM_PATTERNS) + r")\b",
    flags=re.IGNORECASE,
)


def as_string_or_none(value: Any) -> str | None:
    if value is None:
        return None
    if pd.isna(value):
        return None
    text = str(value).strip()
    return text if text else None


def extract_dci(article_name: str) -> str | None:
    match = PARENTHESIS_CONTENT_PATTERN.search(article_name)
    if not match:
        return None
    content = match.group(1).strip().upper()
    return content or None


def extract_dosage(article_name: str) -> str | None:
    match = DOSAGE_PATTERN.search(article_name)
    if not match:
        return None
    return re.sub(r"\s+", "", match.group(0).strip().upper())


def extract_form(article_name: str) -> str | None:
    match = FORM_PATTERN.search(article_name)
    if not match:
        return None
    return match.group(1).strip().upper()


def build_cleaned_article_name(article_name: str | None) -> str | None:
    source = as_string_or_none(article_name)
    if source is None:
        return None

    dci = extract_dci(source)
    article_without_dci = source
    dci_match = PARENTHESIS_CONTENT_PATTERN.search(source)
    if dci_match:
        article_without_dci = source.replace(dci_match.group(0), "").strip()

    dosage = extract_dosage(article_without_dci)
    form = extract_form(article_without_dci)
    cleaned_parts = [piece for piece in (dci, dosage, form) if piece]
    if not cleaned_parts:
        return source
    return " ".join(cleaned_parts).strip()


def parse_excel_date(value: Any) -> date | None:
    if value is None or pd.isna(value):
        return None

    parsed: pd.Timestamp | None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        parsed = pd.to_datetime(value, unit="D", origin="1899-12-30", errors="coerce")
    else:
        parsed = pd.to_datetime(value, errors="coerce", dayfirst=True)

    if pd.isna(parsed):
        return None
    if isinstance(parsed, pd.Timestamp):
        return parsed.date()
    return None


def parse_decimal(value: Any) -> Decimal | None:
    text = as_string_or_none(value)
    if text is None:
        return None
    normalized = text.replace(" ", "").replace(",", ".")
    try:
        return Decimal(normalized)
    except (InvalidOperation, ValueError):
        return None


def parse_integer(value: Any) -> int | None:
    text = as_string_or_none(value)
    if text is None:
        return None
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def parse_positive_integer(value: Any) -> int | None:
    parsed = parse_integer(value)
    if parsed is None or parsed <= 0:
        return None
    return parsed
