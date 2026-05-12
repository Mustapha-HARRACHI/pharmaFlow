from __future__ import annotations

from datetime import date

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from app.models import ArticleItem, DailyConsumption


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


def list_daily_consumptions_by_his_article_ids(
    db: Session,
    *,
    his_article_ids: list[str],
    start_date: date,
    end_date: date,
) -> list[dict]:
    normalized_ids = [value.strip() for value in his_article_ids if value and value.strip()]
    if not normalized_ids:
        return []

    stmt = (
        select(
            DailyConsumption.id,
            DailyConsumption.idarticulo,
            DailyConsumption.consumption_date,
            DailyConsumption.total_quantity,
            DailyConsumption.service_id,
            ArticleItem.name.label("article_name"),
        )
        .outerjoin(ArticleItem, DailyConsumption.idarticulo == ArticleItem.his_article_id)
        .where(
            or_(
                DailyConsumption.idarticulo.in_(normalized_ids),
                func.trim(DailyConsumption.idarticulo).in_(normalized_ids),
            ),
            DailyConsumption.consumption_date >= start_date,
            DailyConsumption.consumption_date <= end_date,
        )
        .order_by(DailyConsumption.consumption_date.desc(), DailyConsumption.id.desc())
    )
    rows = db.execute(stmt).all()
    return [dict(row._mapping) for row in rows]


def get_daily_consumptions_bounds_by_his_article_ids(
    db: Session,
    *,
    his_article_ids: list[str],
) -> tuple[date | None, date | None]:
    normalized_ids = [value.strip() for value in his_article_ids if value and value.strip()]
    if not normalized_ids:
        return None, None

    stmt = select(
        func.min(DailyConsumption.consumption_date),
        func.max(DailyConsumption.consumption_date),
    ).where(
        or_(
            DailyConsumption.idarticulo.in_(normalized_ids),
            func.trim(DailyConsumption.idarticulo).in_(normalized_ids),
        )
    )
    min_date, max_date = db.execute(stmt).one()
    return min_date, max_date
