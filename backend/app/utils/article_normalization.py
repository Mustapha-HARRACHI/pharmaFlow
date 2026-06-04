"""Utilities for article name normalization during imports."""

from __future__ import annotations

import math
import re


NULL_LIKE_VALUES = {"", "NAN", "NONE", "NULL", "N/A", "NA"}

KNOWN_FORMS = [
    "MICROLAVEMENT",
    "SACHETS-DOSE",
    "GOUTTES BUV",
    "SUSP BUV",
    "GTTES BUV",
    "CAPS MOLLE",
    "PULV NASALE",
    "SOL PR INH",
    "INHALATION",
    "COLLUTOIRE",
    "CARTOUCHE",
    "LAVEMENT",
    "COLLYRE",
    "GELULE",
    "SACHET",
    "SIROP",
    "CREME",
    "SPRAY",
    "OVULE",
    "PERF",
    "SER INJ",
    "CP EFF",
    "CP ENR",
    "CP GR",
    "AMP",
    "INJ",
    "PDE",
    "GEL",
    "CP",
]

PARENTHESIZED_PATTERN = re.compile(r"\(([^()]*)\)")
SPACES_PATTERN = re.compile(r"\s+")
DOSAGE_PATTERN = re.compile(
    r"(?<![A-Z0-9])"
    r"\d+(?:[,.]\d+)?"
    r"(?:\s*(?:MG\s*/\s*ML|%|MICROG|MMOL|MCG|MUI|MG|ML|UI|IU|UG|G))"
    r"(?![A-Z0-9])"
)


def normalize_text(text: object) -> str:
    """Return uppercase text with trimmed and collapsed whitespace."""
    if text is None:
        return ""
    if isinstance(text, float) and math.isnan(text):
        return ""

    normalized = SPACES_PATTERN.sub(" ", str(text).strip().upper())
    if normalized in NULL_LIKE_VALUES:
        return ""

    return normalized


def extract_parenthesized_dci(article: str) -> str:
    """Extract the last parenthesized value from an article name."""
    normalized_article = normalize_text(article)
    matches = PARENTHESIZED_PATTERN.findall(normalized_article)
    if not matches:
        return ""

    return normalize_text(matches[-1])


def remove_parentheses_content(article: str) -> str:
    """Remove parenthesized fragments from an article name."""
    normalized_article = normalize_text(article)
    without_parentheses = PARENTHESIZED_PATTERN.sub(" ", normalized_article)
    return normalize_text(without_parentheses)


def extract_dosage(article: str) -> str:
    """Extract the first recognized dosage token from an article name."""
    normalized_article = normalize_text(article)
    match = DOSAGE_PATTERN.search(normalized_article)
    if not match:
        return ""

    return match.group(0).replace(",", ".").replace(" ", "")


def extract_form(article: str) -> str:
    """Extract a known pharmaceutical form from an article name."""
    normalized_article = normalize_text(article)
    for form in KNOWN_FORMS:
        escaped_form = re.escape(form).replace(r"\ ", r"\s+")
        if re.search(rf"(?<![A-Z0-9]){escaped_form}(?![A-Z0-9])", normalized_article):
            return form

    return ""


def build_article_nomenclature(article: object) -> str:
    """Build the normalized article identity used by articles.nomenclature."""
    normalized_article = normalize_text(article)
    if not normalized_article:
        return ""

    dci = extract_parenthesized_dci(normalized_article)
    if not dci:
        return normalized_article

    article_without_dci = remove_parentheses_content(normalized_article)
    parts = [
        dci,
        extract_form(article_without_dci),
        extract_dosage(article_without_dci),
    ]

    return normalize_text(" ".join(part for part in parts if part))


def clean_commercial_articulo(article: object) -> str:
    """Clean the original commercial article label without rebuilding it."""
    return normalize_text(article)
