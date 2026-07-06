"""Utilities for article name normalization during imports."""

from __future__ import annotations

import math
import re


NULL_LIKE_VALUES = {"", "NAN", "NONE", "NULL", "N/A", "NA"}

FORM_PATTERNS = [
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
    "SUPPO"
]

KNOWN_FORMS = sorted(FORM_PATTERNS, key=len, reverse=True)
NEW_ARTICLE_FORM_PATTERNS = (
    "SUSP BUV",
    "GOUTTES BUV",
    "GTTES BUV",
    "SACHETS-DOSE",
    "SACHET DOSE",
    "CAPS MOLLE",
    "PULV NASALE",
    "SOL PR INH",
    "SER INJ",
    "CP GR",
    "CP EFF",
    "CP ENR",
    "CP LP",
    "COLLYRE",
    "GELULE",
    "GÉLULE",
    "SACHET",
    "SIROP",
    "CREME",
    "CRÈME",
    "POMMADE",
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
NEW_ARTICLE_FORM_PATTERN = re.compile(
    r"\b("
    + "|".join(re.escape(form) for form in sorted(NEW_ARTICLE_FORM_PATTERNS, key=len, reverse=True))
    + r")\b",
    flags=re.IGNORECASE,
)
NEW_ARTICLE_NUMBER_PATTERN = r"\d+(?:[.,]\d+)?"
NEW_ARTICLE_ACTIVE_UNITS = (
    "MG",
    "G",
    "MCG",
    "MICROG",
    "UG",
    "UI",
    "IU",
    "MUI",
    "MMOL",
    "UNITE",
    "UNITES",
    "UNITÉ",
    "UNITÉS",
)
NEW_ARTICLE_ACTIVE_UNIT_PATTERN = "|".join(
    re.escape(unit) for unit in sorted(NEW_ARTICLE_ACTIVE_UNITS, key=len, reverse=True)
)
NEW_ARTICLE_DOSAGE_PATTERN = re.compile(
    rf"""
    (?<![A-Z0-9])
    (
        {NEW_ARTICLE_NUMBER_PATTERN}
        (?:\s*[/+]\s*{NEW_ARTICLE_NUMBER_PATTERN})+
        \s*(?:{NEW_ARTICLE_ACTIVE_UNIT_PATTERN})

        |

        {NEW_ARTICLE_NUMBER_PATTERN}
        \s*(?:{NEW_ARTICLE_ACTIVE_UNIT_PATTERN})
        (?:
            \s*/\s*
            (?:{NEW_ARTICLE_NUMBER_PATTERN}\s*)?
            (?:{NEW_ARTICLE_ACTIVE_UNIT_PATTERN}|ML)
        )*
    )
    (?=\W|$)
    """,
    flags=re.IGNORECASE | re.VERBOSE,
)
NEW_ARTICLE_PACKAGING_WORDS = {
    "TUBE",
    "FLACON",
    "BTE",
    "BOITE",
    "BOÎTE",
    "POT",
    "BIDON",
    "SACHET",
    "PAQUET",
}

FINAL_PARENTHESES_PATTERN = re.compile(r"\(([^()]*)\)\s*$")
DCI_LETTER_PATTERN = re.compile(r"[A-ZÀ-ÖØ-Ý]")
SPACES_PATTERN = re.compile(r"\s+")
DOSAGE_PATTERN = re.compile(
    r"""
    (?<!\w)
    \d+(?:[.,]\d+)?
    \s*
    (?:MG|G|MCG|MICROG|UG|ML|UI|IU|MUI|MMOL|%)
    (?:
    \s*
    /
    \s*
    \d*(?:[.,]\d+)?
    \s*
    (?:MG|G|MCG|MICROG|UG|ML|UI|IU|MUI|MMOL|%)?
    )*
    (?=\W|$)
    """,
    flags=re.IGNORECASE | re.VERBOSE,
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


def extract_final_parentheses_content(article: str) -> str:
    """Extract a final parenthesized value from an article name."""
    normalized_article = normalize_text(article)
    match = FINAL_PARENTHESES_PATTERN.search(normalized_article)
    if not match:
        return ""

    return normalize_text(match.group(1))


def is_possible_dci(content: str) -> bool:
    """Return whether final parenthesized content can be treated as a DCI."""
    normalized_content = normalize_text(content)
    if not normalized_content:
        return False
    if not DCI_LETTER_PATTERN.search(normalized_content):
        return False
    if re.search(r"\d", normalized_content):
        return False

    return True


def remove_final_parentheses(article: str) -> str:
    """Remove only a final parenthesized fragment from an article name."""
    normalized_article = normalize_text(article)
    without_final_parentheses = FINAL_PARENTHESES_PATTERN.sub(" ", normalized_article)
    return normalize_text(without_final_parentheses)


def extract_parenthesized_dci(article: str) -> str:
    """Extract a final parenthesized value when it can be a DCI."""
    content = extract_final_parentheses_content(article)
    if not is_possible_dci(content):
        return ""

    return content


def remove_parentheses_content(article: str) -> str:
    """Remove only the final parenthesized fragment from an article name."""
    return remove_final_parentheses(article)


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

    article_without_dci = remove_final_parentheses(normalized_article)
    form = extract_form(article_without_dci)
    dosage = extract_dosage(article_without_dci)
    if not form and not dosage:
        return normalized_article

    parts = [dci, form, dosage]
    return normalize_text(" ".join(part for part in parts if part))


def clean_commercial_articulo(article: object) -> str:
    """Clean the original commercial article label without rebuilding it."""
    return normalize_text(article)


def is_familia_900(familia: object) -> bool:
    """Return whether a family code represents medication articles."""
    if familia is None:
        return False

    try:
        return int(float(str(familia).strip())) == 900
    except (TypeError, ValueError):
        return False


def _extract_new_article_form(article: str) -> str:
    match = NEW_ARTICLE_FORM_PATTERN.search(article)
    if not match:
        return ""

    form = normalize_text(match.group(1))
    return (
        form.replace("GÉLULE", "GELULE")
        .replace("CRÈME", "CREME")
        .replace("GTTES BUV", "GOUTTES BUV")
        .replace("SACHETS-DOSE", "SACHET DOSE")
    )


def _extract_new_article_dosage(article: str) -> str:
    for match in NEW_ARTICLE_DOSAGE_PATTERN.finditer(article):
        dosage = normalize_text(match.group(1)).replace(" ", "").replace(",", ".")
        before = normalize_text(article[max(0, match.start() - 25):match.start()])
        if any(word in before.split()[-3:] for word in NEW_ARTICLE_PACKAGING_WORDS):
            continue

        return dosage

    return ""


def build_new_article_name(article: object, familia: object) -> str:
    """Build a family-aware normalized article name for Articles import."""
    article_clean = normalize_text(article)
    if not article_clean:
        return ""

    if not is_familia_900(familia):
        return article_clean

    dci_candidate = extract_final_parentheses_content(article_clean)
    if not dci_candidate:
        return article_clean

    article_without_parentheses = remove_final_parentheses(article_clean)
    form = _extract_new_article_form(article_without_parentheses)
    dosage = _extract_new_article_dosage(article_without_parentheses)
    if not form or not dosage:
        return article_clean

    return normalize_text(" ".join([dci_candidate, form, dosage]))
