from __future__ import annotations

from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.article import Article
from app.models.atc_code import AtcCode
from app.models.commercial import Commercial
from app.models.therapy import Therapy


ArticleActiveFilter = str

FAMILY_LABELS = {
    900: "F-MEDICAMENTS",
    901: "F-FONGIBLES",
    902: "LAIT MEDICAL",
    903: "PAMP",
    904: "PRESTATION DE DESINFECTION",
    905: "OSTEOSYNTHESE ET PROTHESE",
    906: "R-RADIO-ACTIF PHARMACEUTIQUES",
    907: "GAZ MEDICAUX",
    908: "PRÉPARATION&MATIÈRE PREMIÈRE",
    909: "PREPARATOIRE DE LA PHARMACIE",
    910: "F-PRODUITS SANGUINS LABILES",
    920: "ARTICLES DU LABORATOIRE",
}


def get_family_label(famille_code: int) -> str:
    return FAMILY_LABELS.get(famille_code, f"Famille {famille_code}")


def _article_filters(
    *,
    search: str | None = None,
    famille_code: int | None = None,
    active_filter: ArticleActiveFilter = "all",
) -> list[object]:
    filters: list[object] = []
    if search and search.strip():
        filters.append(Article.nomenclature.ilike(f"%{search.strip()}%"))
    if famille_code is not None:
        filters.append(Article.famille_code == famille_code)
    if active_filter == "active":
        filters.append(Article.active.is_(True))
    elif active_filter == "inactive":
        filters.append(Article.active.is_(False))
    return filters


def count_articles(
    db: Session,
    *,
    search: str | None = None,
    famille_code: int | None = None,
    active_filter: ArticleActiveFilter = "all",
) -> int:
    statement = select(func.count()).select_from(Article).where(
        *_article_filters(
            search=search,
            famille_code=famille_code,
            active_filter=active_filter,
        )
    )
    return int(db.scalar(statement) or 0)


def list_articles_base(
    db: Session,
    *,
    search: str | None = None,
    famille_code: int | None = None,
    active_filter: ArticleActiveFilter = "all",
    page: int = 1,
    page_size: int = 20,
) -> list[Article]:
    safe_page = max(1, page)
    safe_page_size = max(1, page_size)
    statement = (
        select(Article)
        .where(
            *_article_filters(
                search=search,
                famille_code=famille_code,
                active_filter=active_filter,
            )
        )
        .order_by(Article.active.desc(), Article.nomenclature.asc())
        .offset((safe_page - 1) * safe_page_size)
        .limit(safe_page_size)
    )
    return list(db.scalars(statement))


def get_article_commercial_aggregates(
    db: Session,
    article_ids: list[int],
) -> dict[int, dict[str, object]]:
    if not article_ids:
        return {}

    stock_value = func.coalesce(
        func.sum(Commercial.stock * Commercial.prix),
        Decimal("0"),
    ).label("stock_value")
    statement = (
        select(
            Commercial.id_article,
            stock_value,
            func.avg(Commercial.prix).label("prix_moy"),
            func.max(Commercial.prix).label("prix_max"),
        )
        .where(
            Commercial.id_article.is_not(None),
            Commercial.id_article.in_(article_ids),
        )
        .group_by(Commercial.id_article)
    )

    return {
        int(row.id_article): {
            "stock_value": row.stock_value,
            "prix_moy": row.prix_moy,
            "prix_max": row.prix_max,
        }
        for row in db.execute(statement)
        if row.id_article is not None
    }


def get_article_stats(db: Session) -> dict[str, int]:
    statement = select(
        func.count(Article.id_article).label("total"),
        func.coalesce(func.sum(case((Article.active.is_(True), 1), else_=0)), 0).label("active_count"),
        func.coalesce(func.sum(case((Article.active.is_(False), 1), else_=0)), 0).label("inactive_count"),
        func.coalesce(func.sum(case((Article.chaine_froid.is_(True), 1), else_=0)), 0).label("cold_chain_count"),
        func.coalesce(func.sum(case((Article.chaine_froid.is_(False), 1), else_=0)), 0).label("non_cold_chain_count"),
    )
    row = db.execute(statement).one()
    return {
        "total": int(row.total or 0),
        "active_count": int(row.active_count or 0),
        "inactive_count": int(row.inactive_count or 0),
        "cold_chain_count": int(row.cold_chain_count or 0),
        "non_cold_chain_count": int(row.non_cold_chain_count or 0),
    }


def get_family_counts(db: Session) -> list[dict[str, object]]:
    statement = (
        select(Article.famille_code, func.count(Article.id_article).label("count"))
        .group_by(Article.famille_code)
        .order_by(Article.famille_code.asc())
    )
    return [
        {
            "famille_code": row.famille_code,
            "label": get_family_label(row.famille_code),
            "count": int(row.count),
        }
        for row in db.execute(statement)
    ]


def list_atc_codes(db: Session) -> list[AtcCode]:
    statement = select(AtcCode).where(func.trim(AtcCode.dci) != "")
    return list(db.scalars(statement))


def get_therapy_map(db: Session) -> dict[str, str]:
    statement = select(Therapy.niveau_2, Therapy.classe)
    return {row.niveau_2: row.classe for row in db.execute(statement)}


def get_article_by_id(db: Session, id_article: int) -> Article | None:
    return db.get(Article, id_article)


def update_article_flags(
    db: Session,
    *,
    id_article: int,
    chaine_froid: bool | None = None,
    active: bool | None = None,
) -> Article | None:
    article = get_article_by_id(db, id_article)
    if article is None:
        return None

    if chaine_froid is not None:
        article.chaine_froid = chaine_froid
    if active is not None:
        article.active = active

    db.flush()
    return article
