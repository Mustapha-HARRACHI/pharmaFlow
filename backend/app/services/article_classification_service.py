from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.article import Article
from app.models.atc_code import AtcCode
from app.repositories import article_repository
from app.utils.dci_matching import compare_dci, normalize_dci


NO_DCI_VALUE = "Pas de Dci"
NO_DCI_DISPLAY_CLASS = "Dispositif médical"
EMPTY_DISPLAY = "—"


def enrich_article(db: Session, article: Article, *, timestamp: datetime | None = None) -> Article:
    """Compute and persist ATC, therapy class and ABC for one article."""
    atc_codes = article_repository.list_atc_codes(db)
    therapy_map = article_repository.get_therapy_map(db)
    abc_classes = _calculate_all_abc_classes(db)
    _apply_classification(
        article,
        atc_codes=atc_codes,
        therapy_map=therapy_map,
        abc_classes=abc_classes,
        timestamp=timestamp or _now(),
    )
    db.flush()
    return article


def enrich_unclassified_articles(db: Session) -> int:
    articles = list(db.scalars(
        select(Article).where(Article.classification_updated_at.is_(None))
    ))
    if not articles:
        return 0
    _enrich_articles(db, articles)
    return len(articles)


def recalculate_all_articles(db: Session) -> int:
    articles = list(db.scalars(select(Article).order_by(Article.id_article.asc())))
    if not articles:
        return 0
    _enrich_articles(db, articles)
    return len(articles)


def recalculate_abc_classes(db: Session) -> int:
    articles = list(db.scalars(select(Article).order_by(Article.id_article.asc())))
    if not articles:
        return 0

    abc_classes = _calculate_all_abc_classes(db)
    timestamp = _now()
    for article in articles:
        article.abc_class = abc_classes.get(article.id_article) if article.active else None
        article.classification_updated_at = timestamp
    db.flush()
    return len(articles)


def display_atc_code(article: Article) -> str:
    return article.atc_code or EMPTY_DISPLAY


def display_therapy_class(article: Article) -> str:
    return article.therapy_class or EMPTY_DISPLAY


def display_abc_class(article: Article) -> str:
    if not article.active:
        return EMPTY_DISPLAY
    return article.abc_class or EMPTY_DISPLAY


def derive_saved_atc_and_class(
    article_dci: str,
    atc_codes: list[AtcCode],
    therapy_map: dict[str, str],
) -> tuple[str | None, str | None]:
    if normalize_dci(article_dci) == "PAS DE DCI":
        return None, NO_DCI_DISPLAY_CLASS

    best_match: tuple[float, int, AtcCode] | None = None
    for atc_code in atc_codes:
        result = compare_dci(article_dci, atc_code.dci)
        if not result.is_match:
            continue

        priority = 1 if result.match_type in {
            "MATCH_RULE_1_SOFT_EXACT",
            "MATCH_RULE_2_ATC_INCLUDED_IN_ARTICLE",
        } else 0
        candidate = (result.score, priority, atc_code)
        if best_match is None or candidate[:2] > best_match[:2]:
            best_match = candidate

    if best_match is None:
        return None, None

    matched_atc = best_match[2]
    return matched_atc.atc, therapy_map.get(matched_atc.niveau_2)


def _enrich_articles(db: Session, articles: list[Article]) -> None:
    atc_codes = article_repository.list_atc_codes(db)
    therapy_map = article_repository.get_therapy_map(db)
    abc_classes = _calculate_all_abc_classes(db)
    timestamp = _now()
    for article in articles:
        _apply_classification(
            article,
            atc_codes=atc_codes,
            therapy_map=therapy_map,
            abc_classes=abc_classes,
            timestamp=timestamp,
        )
    db.flush()


def _apply_classification(
    article: Article,
    *,
    atc_codes: list[AtcCode],
    therapy_map: dict[str, str],
    abc_classes: dict[int, str],
    timestamp: datetime,
) -> None:
    atc_code, therapy_class = derive_saved_atc_and_class(
        article.dci,
        atc_codes,
        therapy_map,
    )
    article.atc_code = atc_code
    article.therapy_class = therapy_class
    article.abc_class = abc_classes.get(article.id_article) if article.active else None
    article.classification_updated_at = timestamp


def _calculate_all_abc_classes(db: Session) -> dict[int, str]:
    total = article_repository.count_articles(db)
    articles = article_repository.list_articles_base(db, page=1, page_size=max(1, total))
    article_ids = [article.id_article for article in articles]
    aggregates = article_repository.get_article_commercial_aggregates(db, article_ids)
    consumed_quantities = article_repository.get_article_consumption_totals(db, article_ids)
    consumption_values = _calculate_consumption_values(consumed_quantities, aggregates)
    active_article_ids = [article.id_article for article in articles if article.active]
    return _calculate_abc_classes(consumption_values, active_article_ids)


def _calculate_consumption_values(
    consumed_quantities: dict[int, Decimal | float | int],
    aggregates: dict[int, dict[str, object]],
) -> dict[int, Decimal]:
    consumption_values: dict[int, Decimal] = {}
    article_ids = set(consumed_quantities) | set(aggregates)
    for article_id in article_ids:
        total_qte = Decimal(str(consumed_quantities.get(article_id, 0) or 0))
        prix_moy = Decimal(str(aggregates.get(article_id, {}).get("prix_moy") or 0))
        consumption_values[article_id] = total_qte * prix_moy
    return consumption_values


def _calculate_abc_classes(
    consumption_values_by_article_id: dict[int, Decimal | float | int],
    active_article_ids: list[int],
) -> dict[int, str]:
    consumption_values = {
        article_id: Decimal(str(consumption_values_by_article_id.get(article_id, 0) or 0))
        for article_id in active_article_ids
    }
    total_global = sum(consumption_values.values(), Decimal("0"))
    if total_global <= 0:
        return {}

    abc_classes: dict[int, str] = {}
    cumulative = Decimal("0")
    for article_id in sorted(active_article_ids, key=lambda item_id: consumption_values[item_id], reverse=True):
        if consumption_values[article_id] <= 0:
            abc_classes[article_id] = "C"
            continue

        cumulative += consumption_values[article_id]
        cumulative_percentage = (cumulative / total_global) * Decimal("100")
        if cumulative_percentage <= Decimal("80"):
            abc_classes[article_id] = "A"
        elif cumulative_percentage <= Decimal("95"):
            abc_classes[article_id] = "B"
        else:
            abc_classes[article_id] = "C"
    return abc_classes


def _now() -> datetime:
    return datetime.now(timezone.utc)
