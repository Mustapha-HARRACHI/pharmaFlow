"""Utilities for matching article DCI values to ATC reference DCI values."""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
import math
import re
import unicodedata


NULL_LIKE_VALUES = {"", "NAN", "NONE", "NULL", "N/A", "NA"}
NON_ALNUM_PATTERN = re.compile(r"[^A-Z0-9]+")
SPACES_PATTERN = re.compile(r"\s+")
PAS_DE_DCI_NORMALIZED = "PAS DE DCI"


@dataclass(frozen=True)
class DciMatchResult:
    is_match: bool
    match_type: str
    score: float
    article_normalized: str
    atc_normalized: str


def _is_null_like(text: object) -> bool:
    if text is None:
        return True
    if isinstance(text, float) and math.isnan(text):
        return True
    return str(text).strip().upper() in NULL_LIKE_VALUES


def remove_accents(text: object) -> str:
    """Remove accents from text using Unicode normalization."""
    if _is_null_like(text):
        return ""

    normalized = unicodedata.normalize("NFKD", str(text))
    return "".join(char for char in normalized if not unicodedata.combining(char))


def normalize_dci(text: object) -> str:
    """Normalize a DCI value for deterministic comparisons."""
    if _is_null_like(text):
        return ""

    without_accents = remove_accents(text).upper()
    alphanumeric_spaced = NON_ALNUM_PATTERN.sub(" ", without_accents)
    normalized = SPACES_PATTERN.sub(" ", alphanumeric_spaced).strip()
    if normalized in NULL_LIKE_VALUES:
        return ""

    return normalized


def remove_final_e(text: str) -> str:
    """Remove a final E from words long enough to carry French endings."""
    words = []
    for word in text.split():
        if len(word) > 4 and word.endswith("E"):
            words.append(word[:-1])
        else:
            words.append(word)
    return " ".join(words)


def normalize_dci_soft(text: object) -> str:
    """Normalize DCI text and soften common French/English final E differences."""
    return remove_final_e(normalize_dci(text))


def fuzzy_score(a: str, b: str) -> float:
    """Return the SequenceMatcher ratio between two strings."""
    return SequenceMatcher(None, a, b).ratio()


def compare_dci(
    dci_article: object,
    dci_atc: object,
    fuzzy_threshold: float = 0.75,
) -> DciMatchResult:
    """Compare article and ATC DCI values using exact, inclusion, then fuzzy rules."""
    article_soft = normalize_dci_soft(dci_article)
    atc_soft = normalize_dci_soft(dci_atc)

    if not article_soft or not atc_soft or article_soft == PAS_DE_DCI_NORMALIZED:
        return DciMatchResult(
            is_match=False,
            match_type="NO_MATCH",
            score=fuzzy_score(article_soft, atc_soft),
            article_normalized=article_soft,
            atc_normalized=atc_soft,
        )

    if article_soft == atc_soft:
        return DciMatchResult(
            is_match=True,
            match_type="MATCH_RULE_1_SOFT_EXACT",
            score=1.0,
            article_normalized=article_soft,
            atc_normalized=atc_soft,
        )

    if len(atc_soft) >= 5 and atc_soft in article_soft:
        return DciMatchResult(
            is_match=True,
            match_type="MATCH_RULE_2_ATC_INCLUDED_IN_ARTICLE",
            score=1.0,
            article_normalized=article_soft,
            atc_normalized=atc_soft,
        )

    score = fuzzy_score(article_soft, atc_soft)
    if score > fuzzy_threshold:
        return DciMatchResult(
            is_match=True,
            match_type="MATCH_RULE_3_FUZZY",
            score=score,
            article_normalized=article_soft,
            atc_normalized=atc_soft,
        )

    return DciMatchResult(
        is_match=False,
        match_type="NO_MATCH",
        score=score,
        article_normalized=article_soft,
        atc_normalized=atc_soft,
    )
