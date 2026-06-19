from __future__ import annotations

from calendar import monthrange
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.article import Article
from app.models.commercial import Commercial
from app.models.consommation import Consommation
from app.models.depot import Depot


RISK_FAMILY_CODE = 900
MIN_POSITIVE_WEEKS = 5


@dataclass(frozen=True)
class RiskCommercialLine:
    id_article: int
    idarticulo: int
    articulo: str
    stock: int
    lot: str | None
    date_peremption: date | None
    depot_label: str | None


def get_data_reference_date(db: Session) -> date | None:
    return db.scalar(select(func.max(Consommation.date_consommation)))


def count_family_900_article_candidates(
    db: Session,
    *,
    search: str | None = None,
) -> int:
    statement = select(func.count()).select_from(Article).where(
        Article.id_article.in_(_eligible_article_ids(db)),
        *_search_filters(search),
    )
    return int(db.scalar(statement) or 0)


def list_family_900_article_candidates(
    db: Session,
    *,
    page: int,
    page_size: int,
    search: str | None = None,
) -> list[Article]:
    statement = (
        select(Article)
        .where(
            Article.id_article.in_(_eligible_article_ids(db)),
            *_search_filters(search),
        )
        .order_by(Article.nomenclature.asc(), Article.id_article.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(db.scalars(statement))


def get_commercial_lines_for_articles(
    db: Session,
    article_ids: Sequence[int],
) -> dict[int, list[RiskCommercialLine]]:
    if not article_ids:
        return {}

    statement = (
        select(
            Commercial.id_article,
            Commercial.idarticulo,
            Commercial.articulo,
            Commercial.stock,
            Commercial.lot,
            Commercial.date_peremption,
            Depot.depot.label("depot_label"),
        )
        .outerjoin(Depot, Depot.code_depot == Commercial.code_depot)
        .where(
            Commercial.id_article.is_not(None),
            Commercial.id_article.in_(article_ids),
        )
        .order_by(Commercial.id_article.asc(), Commercial.idarticulo.asc())
    )
    lines_by_article: dict[int, list[RiskCommercialLine]] = {
        article_id: [] for article_id in article_ids
    }
    for row in db.execute(statement):
        if row.id_article is None:
            continue
        article_id = int(row.id_article)
        lines_by_article.setdefault(article_id, []).append(
            RiskCommercialLine(
                id_article=article_id,
                idarticulo=int(row.idarticulo),
                articulo=row.articulo,
                stock=int(row.stock or 0),
                lot=row.lot,
                date_peremption=row.date_peremption,
                depot_label=row.depot_label,
            )
        )
    return lines_by_article


def get_consumptions_for_articles(
    db: Session,
    articles: Sequence[Article],
    *,
    reference_date: date,
) -> dict[int, list[Consommation]]:
    if not articles:
        return {}

    article_ids = [article.id_article for article in articles]
    earliest_date = _subtract_calendar_months(reference_date, 15)
    statement = (
        select(Article.id_article, Consommation)
        .join(
            Consommation,
            (Consommation.famille_code == Article.famille_code)
            & (Consommation.article == Article.nomenclature),
        )
        .where(
            Article.id_article.in_(article_ids),
            Consommation.date_consommation > earliest_date,
            Consommation.date_consommation <= reference_date,
        )
        .order_by(
            Article.id_article.asc(),
            Consommation.date_consommation.asc(),
            Consommation.id_consommation.asc(),
        )
    )
    rows_by_article: dict[int, list[Consommation]] = {
        article_id: [] for article_id in article_ids
    }
    for article_id, consumption in db.execute(statement):
        rows_by_article[int(article_id)].append(consumption)
    return rows_by_article


def _eligible_article_ids(db: Session):
    week_bucket = _week_bucket_expression(db)
    return (
        select(Article.id_article)
        .join(
            Consommation,
            (Consommation.famille_code == Article.famille_code)
            & (Consommation.article == Article.nomenclature),
        )
        .where(
            Article.famille_code == RISK_FAMILY_CODE,
            Consommation.qte > 0,
        )
        .group_by(Article.id_article)
        .having(func.count(func.distinct(week_bucket)) >= MIN_POSITIVE_WEEKS)
    )


def _week_bucket_expression(db: Session):
    dialect_name = db.get_bind().dialect.name
    if dialect_name == "sqlite":
        return func.strftime("%Y-%W", Consommation.date_consommation)
    return func.date_trunc("week", Consommation.date_consommation)


def _search_filters(search: str | None) -> list[object]:
    if not search or not search.strip():
        return []
    pattern = f"%{search.strip()}%"
    return [Article.nomenclature.ilike(pattern)]


def _subtract_calendar_months(value: date, months: int) -> date:
    total_months = (value.year * 12 + value.month - 1) - months
    target_year, zero_based_month = divmod(total_months, 12)
    target_month = zero_based_month + 1
    target_day = min(value.day, monthrange(target_year, target_month)[1])
    return date(target_year, target_month, target_day)
