from __future__ import annotations

from decimal import Decimal
from math import ceil
from typing import Any

from sqlalchemy.orm import Session

from app.models.article import Article
from app.models.atc_code import AtcCode
from app.repositories import article_repository
from app.schemas.articles import (
    ArticleActiveFilter,
    ArticleFamilyOption,
    ArticleListItem,
    ArticleListResponse,
    ArticleListStats,
    ArticlePatch,
    ArticleSortBy,
    ArticleSortOrder,
)
from app.utils.dci_matching import compare_dci, normalize_dci


NO_DCI_DISPLAY_CLASS = "Dispositif médical"
EMPTY_DISPLAY = "—"


def derive_atc_and_class(
    article_dci: str,
    atc_codes: list[AtcCode],
    therapy_map: dict[str, str],
) -> dict[str, str | None]:
    if normalize_dci(article_dci) == "PAS DE DCI":
        return {
            "atc": EMPTY_DISPLAY,
            "niveau_2": None,
            "classe": NO_DCI_DISPLAY_CLASS,
        }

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
        return {
            "atc": EMPTY_DISPLAY,
            "niveau_2": None,
            "classe": EMPTY_DISPLAY,
        }

    matched_atc = best_match[2]
    return {
        "atc": matched_atc.atc,
        "niveau_2": matched_atc.niveau_2,
        "classe": therapy_map.get(matched_atc.niveau_2, EMPTY_DISPLAY),
    }


def calculate_abc_classes(
    stock_values_by_article_id: dict[int, Decimal | float | int],
    active_article_ids: list[int],
) -> dict[int, str]:
    stock_values = {
        article_id: Decimal(str(stock_values_by_article_id.get(article_id, 0) or 0))
        for article_id in active_article_ids
    }
    total_global = sum(stock_values.values(), Decimal("0"))
    if total_global <= 0:
        return {article_id: EMPTY_DISPLAY for article_id in active_article_ids}

    abc_classes: dict[int, str] = {}
    cumulative = Decimal("0")
    for article_id in sorted(active_article_ids, key=lambda item_id: stock_values[item_id], reverse=True):
        cumulative += stock_values[article_id]
        cumulative_percentage = (cumulative / total_global) * Decimal("100")
        if cumulative_percentage <= Decimal("80"):
            abc_classes[article_id] = "A"
        elif cumulative_percentage <= Decimal("95"):
            abc_classes[article_id] = "B"
        else:
            abc_classes[article_id] = "C"

    return abc_classes


def abc_sort_rank(value: str | None, sort_order: ArticleSortOrder) -> int:
    if sort_order == "desc":
        ranks = {"C": 1, "B": 2, "A": 3}
    else:
        ranks = {"A": 1, "B": 2, "C": 3}
    return ranks.get(value or EMPTY_DISPLAY, 99)


def price_sort_key(value: Decimal | float | int | str | None, sort_order: ArticleSortOrder) -> tuple[int, Decimal]:
    if value is None or value == "":
        return (1, Decimal("0"))
    try:
        amount = Decimal(str(value))
    except Exception:
        return (1, Decimal("0"))
    if sort_order == "desc":
        amount = -amount
    return (0, amount)


def build_article_list_response(
    db: Session,
    *,
    search: str | None = None,
    famille_code: int | None = None,
    page: int = 1,
    page_size: int = 20,
    sort_by: ArticleSortBy | None = None,
    sort_order: ArticleSortOrder = "asc",
    active_filter: ArticleActiveFilter = "all",
) -> ArticleListResponse:
    safe_page = max(1, page)
    safe_page_size = max(1, page_size)
    total = article_repository.count_articles(
        db,
        search=search,
        famille_code=famille_code,
        active_filter=active_filter,
    )
    matching_articles = article_repository.list_articles_base(
        db,
        search=search,
        famille_code=famille_code,
        active_filter=active_filter,
        page=1,
        page_size=max(1, total),
    )

    aggregate_article_ids = [article.id_article for article in matching_articles]
    aggregates = article_repository.get_article_commercial_aggregates(db, aggregate_article_ids)
    stock_values = {
        article_id: aggregate.get("stock_value", 0) or 0
        for article_id, aggregate in aggregates.items()
    }
    active_article_ids = [
        article.id_article for article in matching_articles if article.active
    ]
    abc_classes = calculate_abc_classes(stock_values, active_article_ids)

    atc_codes = article_repository.list_atc_codes(db)
    therapy_map = article_repository.get_therapy_map(db)
    stats = article_repository.get_article_stats(db)
    families = article_repository.get_family_counts(db)
    enriched_items = [
        _build_article_list_item(
            article,
            aggregate=aggregates.get(article.id_article, {}),
            abc_class=abc_classes.get(article.id_article, EMPTY_DISPLAY)
            if article.active
            else EMPTY_DISPLAY,
            atc_codes=atc_codes,
            therapy_map=therapy_map,
        )
        for article in matching_articles
    ]
    sorted_items = _sort_article_list_items(
        enriched_items,
        sort_by=sort_by,
        sort_order=sort_order,
        active_filter=active_filter,
    )
    start = (safe_page - 1) * safe_page_size
    paginated_items = sorted_items[start:start + safe_page_size]

    return ArticleListResponse(
        items=paginated_items,
        total=total,
        page=safe_page,
        page_size=safe_page_size,
        pages=ceil(total / safe_page_size),
        stats=ArticleListStats(**stats),
        families=[ArticleFamilyOption(**family) for family in families],
    )


def _sort_article_list_items(
    items: list[ArticleListItem],
    *,
    sort_by: ArticleSortBy | None,
    sort_order: ArticleSortOrder,
    active_filter: ArticleActiveFilter,
) -> list[ArticleListItem]:
    if sort_by is None:
        return items

    def active_group(item: ArticleListItem) -> int:
        if active_filter != "all":
            return 0
        return 0 if item.active else 1

    if sort_by == "abc":
        return sorted(
            items,
            key=lambda item: (
                active_group(item),
                abc_sort_rank(item.abc_class, sort_order),
                item.nomenclature,
            ),
        )

    return sorted(
        items,
        key=lambda item: (
            active_group(item),
            price_sort_key(getattr(item, sort_by), sort_order),
            item.nomenclature,
        ),
    )


def patch_article_flags(
    db: Session,
    *,
    id_article: int,
    patch: ArticlePatch,
) -> ArticleListItem | None:
    article = article_repository.update_article_flags(
        db,
        id_article=id_article,
        chaine_froid=patch.chaine_froid,
        active=patch.active,
    )
    if article is None:
        return None

    db.commit()
    db.refresh(article)

    total = article_repository.count_articles(db)
    all_articles = article_repository.list_articles_base(db, page=1, page_size=max(1, total))
    all_article_ids = [row.id_article for row in all_articles]
    aggregates = article_repository.get_article_commercial_aggregates(db, all_article_ids)
    stock_values = {
        article_id: aggregate.get("stock_value", 0) or 0
        for article_id, aggregate in aggregates.items()
    }
    abc_classes = calculate_abc_classes(
        stock_values,
        [row.id_article for row in all_articles if row.active],
    )

    return _build_article_list_item(
        article,
        aggregate=aggregates.get(article.id_article, {}),
        abc_class=abc_classes.get(article.id_article, EMPTY_DISPLAY)
        if article.active
        else EMPTY_DISPLAY,
        atc_codes=article_repository.list_atc_codes(db),
        therapy_map=article_repository.get_therapy_map(db),
    )


def _build_article_list_item(
    article: Article,
    *,
    aggregate: dict[str, Any],
    abc_class: str,
    atc_codes: list[AtcCode],
    therapy_map: dict[str, str],
) -> ArticleListItem:
    atc_info = derive_atc_and_class(article.dci, atc_codes, therapy_map)
    return ArticleListItem(
        id_article=article.id_article,
        dci=article.dci,
        nomenclature=article.nomenclature,
        famille_code=article.famille_code,
        famille_label=article_repository.get_family_label(article.famille_code),
        atc=atc_info["atc"],
        niveau_2=atc_info["niveau_2"],
        classe=atc_info["classe"],
        abc_class=abc_class,
        stock_value=aggregate.get("stock_value", 0) or 0,
        prix_moy=aggregate.get("prix_moy"),
        prix_max=aggregate.get("prix_max"),
        chaine_froid=article.chaine_froid,
        active=article.active,
    )
