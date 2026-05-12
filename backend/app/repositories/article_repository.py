from __future__ import annotations

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from app.models import ArticleItem


def list_articles(
    db: Session,
    *,
    page: int,
    page_size: int,
    search: str | None,
    family_code: int | None,
    include_inactive: bool,
    sort_by: str,
    sort_dir: str,
) -> tuple[list[ArticleItem], int]:
    stmt = select(ArticleItem)

    if not include_inactive:
        stmt = stmt.where(ArticleItem.is_active.is_(True))
    if family_code is not None:
        stmt = stmt.where(ArticleItem.family_code == family_code)
    if search:
        like_pattern = f"%{search}%"
        stmt = stmt.where(
            or_(
                ArticleItem.his_article_id.ilike(like_pattern),
                ArticleItem.name.ilike(like_pattern),
                ArticleItem.lot.ilike(like_pattern),
                ArticleItem.pareto_classification.ilike(like_pattern),
                ArticleItem.atc.ilike(like_pattern),
                cast(ArticleItem.stock, String).ilike(like_pattern),
                cast(ArticleItem.family_code, String).ilike(like_pattern),
            )
        )

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = int(db.scalar(count_stmt) or 0)

    sortable_columns = {
        "his_article_id": ArticleItem.his_article_id,
        "name": ArticleItem.name,
        "family_code": ArticleItem.family_code,
        "lot": ArticleItem.lot,
        "stock": ArticleItem.stock,
        "pareto_classification": ArticleItem.pareto_classification,
        "atc": ArticleItem.atc,
        "cold_chain": ArticleItem.cold_chain,
        "updated_at": ArticleItem.updated_at,
        "created_at": ArticleItem.created_at,
    }
    sort_column = sortable_columns.get(sort_by, ArticleItem.updated_at)
    sort_order = sort_column.asc().nullslast() if sort_dir == "asc" else sort_column.desc().nullslast()
    tie_breaker = ArticleItem.id.asc() if sort_dir == "asc" else ArticleItem.id.desc()

    offset = (page - 1) * page_size
    rows = list(
        db.scalars(
            stmt.order_by(sort_order, tie_breaker).offset(offset).limit(page_size)
        ).all()
    )
    return rows, total


def list_family_codes(db: Session, *, include_inactive: bool) -> list[tuple[int, int]]:
    stmt = (
        select(ArticleItem.family_code, func.count(ArticleItem.id))
        .where(ArticleItem.family_code.is_not(None))
        .group_by(ArticleItem.family_code)
        .order_by(ArticleItem.family_code.asc())
    )
    if not include_inactive:
        stmt = stmt.where(ArticleItem.is_active.is_(True))
    return [(int(code), int(count)) for code, count in db.execute(stmt).all() if code is not None]


def get_by_id(db: Session, article_id: int) -> ArticleItem | None:
    return db.get(ArticleItem, article_id)


def get_by_his_article_id(db: Session, his_article_id: str) -> ArticleItem | None:
    return db.scalar(select(ArticleItem).where(ArticleItem.his_article_id == his_article_id))


def create(db: Session, article: ArticleItem) -> ArticleItem:
    db.add(article)
    db.flush()
    return article
