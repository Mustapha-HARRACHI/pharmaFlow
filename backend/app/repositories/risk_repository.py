from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from sqlalchemy import delete, func, nullslast, select
from sqlalchemy.orm import Session, selectinload

from app.models.article_risk import ArticleRisk, ArticleRiskLine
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
    statement = (
        select(Article.id_article, Consommation)
        .join(
            Consommation,
            (Consommation.famille_code == Article.famille_code)
            & (Consommation.article == Article.nomenclature),
        )
        .where(
            Article.id_article.in_(article_ids),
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


def count_cached_risks(
    db: Session,
    *,
    article_ids: Sequence[int],
    search: str | None = None,
) -> int:
    if not article_ids:
        return 0
    statement = select(func.count()).select_from(ArticleRisk).where(
        ArticleRisk.id_article.in_(article_ids),
        *_cache_search_filters(search),
    )
    return int(db.scalar(statement) or 0)


def list_cached_risks(
    db: Session,
    *,
    article_ids: Sequence[int],
    page: int,
    page_size: int,
    search: str | None = None,
    sort_by: str | None = None,
    sort_dir: str = "asc",
) -> list[ArticleRisk]:
    if not article_ids:
        return []
    order_by = _cache_order_by(sort_by=sort_by, sort_dir=sort_dir)

    statement = (
        select(ArticleRisk)
        .options(selectinload(ArticleRisk.commercial_lines))
        .where(
            ArticleRisk.id_article.in_(article_ids),
            *_cache_search_filters(search),
        )
        .order_by(*order_by, ArticleRisk.id_article.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(db.scalars(statement))


def get_cached_risk_article_ids(
    db: Session,
    article_ids: Sequence[int],
) -> set[int]:
    if not article_ids:
        return set()
    statement = select(ArticleRisk.id_article).where(
        ArticleRisk.id_article.in_(article_ids)
    )
    return {int(article_id) for article_id in db.scalars(statement)}


def get_cached_risk_versions(
    db: Session,
    article_ids: Sequence[int],
) -> dict[int, str]:
    if not article_ids:
        return {}
    statement = select(
        ArticleRisk.id_article,
        ArticleRisk.coverage_version,
    ).where(ArticleRisk.id_article.in_(article_ids))
    return {
        int(row.id_article): str(row.coverage_version)
        for row in db.execute(statement)
    }


def get_cached_risk_line_complete_article_ids(
    db: Session,
    article_ids: Sequence[int],
) -> set[int]:
    if not article_ids:
        return set()

    commercial_counts = {
        int(row.id_article): int(row.line_count)
        for row in db.execute(
            select(
                Commercial.id_article,
                func.count(Commercial.idarticulo).label("line_count"),
            )
            .where(
                Commercial.id_article.is_not(None),
                Commercial.id_article.in_(article_ids),
            )
            .group_by(Commercial.id_article)
        )
        if row.id_article is not None
    }
    cached_line_counts = {
        int(row.id_article): int(row.line_count)
        for row in db.execute(
            select(
                ArticleRiskLine.id_article,
                func.count(ArticleRiskLine.id).label("line_count"),
            )
            .where(ArticleRiskLine.id_article.in_(article_ids))
            .group_by(ArticleRiskLine.id_article)
        )
    }

    complete: set[int] = set()
    for article_id in article_ids:
        expected_count = commercial_counts.get(int(article_id), 0)
        if cached_line_counts.get(int(article_id), 0) == expected_count:
            complete.add(int(article_id))
    return complete


def count_cached_risk_lines(
    db: Session,
    *,
    article_ids: Sequence[int],
) -> int:
    if not article_ids:
        return 0
    statement = select(func.count()).select_from(ArticleRiskLine).where(
        ArticleRiskLine.id_article.in_(article_ids)
    )
    return int(db.scalar(statement) or 0)


def normalize_cached_risk_levels(
    db: Session,
    article_ids: Sequence[int] | None = None,
) -> int:
    statement = select(ArticleRisk)
    if article_ids:
        statement = statement.where(ArticleRisk.id_article.in_(article_ids))

    updated = 0
    for row in db.scalars(statement):
        shortage_level = _french_shortage_level(row.shortage_level)
        shortage_rank = _shortage_rank(shortage_level)
        row_changed = row.shortage_level != shortage_level or row.shortage_rank != shortage_rank
        if row_changed:
            row.shortage_level = shortage_level
            row.shortage_rank = shortage_rank

        line_changed = False
        for line in row.commercial_lines:
            line_level = _french_shortage_level(line.shortage_level)
            line_rank = _shortage_rank(line_level)
            if line.shortage_level == line_level and line.shortage_rank == line_rank:
                continue
            line.shortage_level = line_level
            line.shortage_rank = line_rank
            line_changed = True

        if row_changed or line_changed:
            updated += 1

    if updated:
        db.flush()
    return updated


def upsert_cached_risk(
    db: Session,
    *,
    item: object,
    famille_code: int,
    reference_date: date,
    coverage_version: str,
) -> ArticleRisk:
    article_id = int(getattr(item, "article_id"))
    cache = db.scalar(
        select(ArticleRisk).where(ArticleRisk.id_article == article_id)
    )
    if cache is None:
        cache = ArticleRisk(id_article=article_id)
        db.add(cache)

    shortage_level = _french_shortage_level(getattr(item, "shortage").level)
    cache.nomenclature = getattr(item, "nomenclature")
    cache.famille_code = famille_code
    cache.stock_total = getattr(item, "stock_total")
    cache.prevision_qte = getattr(item, "prevision_qte")
    cache.manque_qte = getattr(item, "manque_qte")
    cache.nearest_expiry_date = getattr(item, "nearest_expiry_date")
    cache.risk_expiration_percentage = getattr(item, "expiry").worst_percent
    cache.shortage_level = shortage_level
    cache.shortage_rank = _shortage_rank(shortage_level)
    cache.safety_stock = getattr(item, "forecast").stock_securite
    cache.reorder_point = getattr(item, "forecast").point_cmd
    traditional = getattr(item, "traditional", None)
    cache.stock_min_trad = (
        getattr(traditional, "stock_min_trad", None)
        if traditional is not None
        else None
    )
    cache.stock_max_trad = (
        getattr(traditional, "stock_max_trad", None)
        if traditional is not None
        else None
    )
    cache.point_cmd_trad = (
        getattr(traditional, "point_cmd_trad", None)
        if traditional is not None
        else None
    )
    cache.reference_date = reference_date
    cache.coverage_version = coverage_version
    db.flush()
    _replace_cached_risk_lines(db, cache=cache, item=item)
    return cache


def delete_cached_risks_except(
    db: Session,
    *,
    article_ids: Sequence[int],
) -> int:
    statement = delete(ArticleRisk)
    if article_ids:
        statement = statement.where(ArticleRisk.id_article.not_in(article_ids))
    result = db.execute(statement)
    return int(result.rowcount or 0)


def _replace_cached_risk_lines(
    db: Session,
    *,
    cache: ArticleRisk,
    item: object,
) -> None:
    db.execute(
        delete(ArticleRiskLine).where(ArticleRiskLine.article_risk_id == cache.id)
    )
    cache.commercial_lines = []
    lines: list[ArticleRiskLine] = []
    for index, line in enumerate(getattr(item, "commercial_lines", []), start=1):
        shortage_level = _french_shortage_level(
            getattr(line, "shortage_level", None)
            or getattr(line, "rupture_level", None)
        )
        lines.append(
            ArticleRiskLine(
                article_risk_id=cache.id,
                id_article=cache.id_article,
                idarticulo=getattr(line, "idarticulo", None),
                nom_commercial=getattr(line, "articulo", None),
                lot=getattr(line, "lot", None),
                depot_label=getattr(line, "depot_label", None),
                stock=getattr(line, "stock_initial"),
                prevision_qte=getattr(line, "prevision_qte", None),
                expiry_date=getattr(line, "expiry_date", None),
                risk_expiration_percentage=getattr(line, "expiry_risk_percent", None),
                remaining_at_expiry=getattr(line, "remaining_at_expiry", None),
                demand_until_expiry_qte=getattr(line, "demand_until_expiry_qte", None),
                interval_forecast_qte=getattr(line, "interval_forecast_qte", None),
                incoming_deficit_qte=getattr(line, "incoming_deficit_qte", None),
                effective_stock_qte=getattr(line, "effective_stock_qte", None),
                balance_qte=getattr(line, "balance_qte", None),
                manque_qte=getattr(line, "manque_qte", None),
                shortage_level=shortage_level,
                shortage_rank=_shortage_rank(shortage_level),
                expiry_risk_score=getattr(line, "expiry_risk_score", None),
                calculation_status=getattr(line, "calculation_status"),
                fefo_rank=index,
            )
        )
    cache.commercial_lines = lines
    db.flush()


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


def _cache_search_filters(search: str | None) -> list[object]:
    if not search or not search.strip():
        return []
    pattern = f"%{search.strip()}%"
    return [ArticleRisk.nomenclature.ilike(pattern)]


def _cache_order_by(*, sort_by: str | None, sort_dir: str):
    if sort_by is None:
        return [
            nullslast(ArticleRisk.nearest_expiry_date.asc()),
            ArticleRisk.shortage_rank.desc(),
        ]
    sort_expression = _cache_sort_expression(sort_by)
    if sort_by == "nearest_expiry_date":
        sort_expression = nullslast(sort_expression.desc() if sort_dir == "desc" else sort_expression.asc())
        return [sort_expression, ArticleRisk.shortage_rank.desc()]
    elif sort_dir == "desc":
        sort_expression = sort_expression.desc()
    else:
        sort_expression = sort_expression.asc()
    return [sort_expression]


def _cache_sort_expression(sort_by: str | None):
    if sort_by == "stock_securite":
        return ArticleRisk.safety_stock
    if sort_by == "point_cmd":
        return ArticleRisk.reorder_point
    if sort_by == "stock_total":
        return ArticleRisk.stock_total
    if sort_by == "prevision_qte":
        return ArticleRisk.prevision_qte
    if sort_by == "manque_qte":
        return ArticleRisk.manque_qte
    if sort_by == "nearest_expiry_date":
        return ArticleRisk.nearest_expiry_date
    if sort_by == "shortage_level":
        return ArticleRisk.shortage_rank
    if sort_by == "expiry_percent":
        return ArticleRisk.risk_expiration_percentage
    return ArticleRisk.nomenclature


def _french_shortage_level(value: str | None) -> str:
    return {
        "high": "Élevé",
        "medium": "Moyen",
        "low": "Faible",
        "Élevé": "Élevé",
        "Moyen": "Moyen",
        "Faible": "Faible",
    }.get(value or "", "Inconnu")


def _shortage_rank(value: str) -> int:
    return {
        "Élevé": 3,
        "Moyen": 2,
        "Faible": 1,
        "Inconnu": 0,
    }.get(value, 0)
