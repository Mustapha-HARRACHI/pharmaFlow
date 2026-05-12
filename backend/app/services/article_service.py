from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models import ArticleItem
from app.repositories import article_repository
from app.schemas.articles import (
    ArticleConsumptionChartPoint,
    ArticleConsumptionDashboard,
    ArticleConsumptionTableRow,
    ArticleCreate,
    ArticleListPage,
    ArticleRead,
    ArticleUpdate,
    FamilyCodeOption,
)


def _normalize_his_id(value: str) -> str:
    return value.strip()


def _normalize_name(value: str) -> str:
    return value.strip()


def _normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _normalize_pareto(value: str | None) -> str | None:
    text = _normalize_optional_text(value)
    if text is None:
        return None
    upper = text.upper()
    if upper not in {"A", "B", "C"}:
        raise AppException("Pareto classification must be one of: A, B, C.", status_code=400)
    return upper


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
) -> ArticleListPage:
    normalized_search = _normalize_optional_text(search)
    rows, total = article_repository.list_articles(
        db,
        page=page,
        page_size=page_size,
        search=normalized_search,
        family_code=family_code,
        include_inactive=include_inactive,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    return ArticleListPage(
        items=[ArticleRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def list_family_codes(db: Session, *, include_inactive: bool) -> list[FamilyCodeOption]:
    rows = article_repository.list_family_codes(db, include_inactive=include_inactive)
    return [FamilyCodeOption(value=value, count=count) for value, count in rows]


def get_article_or_404(db: Session, article_id: int) -> ArticleItem:
    row = article_repository.get_by_id(db, article_id)
    if row is None:
        raise AppException(f"Article {article_id} not found.", status_code=404)
    return row


def create_article(db: Session, payload: ArticleCreate) -> ArticleRead:
    his_article_id = _normalize_his_id(payload.his_article_id)
    name = _normalize_name(payload.name)
    if not his_article_id:
        raise AppException("HIS article ID is required.", status_code=400)
    if not name:
        raise AppException("Article name is required.", status_code=400)

    existing = article_repository.get_by_his_article_id(db, his_article_id)
    if existing is not None:
        raise AppException(f"Article with HIS ID '{his_article_id}' already exists.", status_code=409)

    row = ArticleItem(
        his_article_id=his_article_id,
        name=name,
        family_code=payload.family_code,
        lot=_normalize_optional_text(payload.lot),
        date_permp=payload.date_permp,
        date_1er_entree=payload.date_1er_entree,
        stock=payload.stock,
        pareto_classification=_normalize_pareto(payload.pareto_classification),
        atc=_normalize_optional_text(payload.atc),
        cold_chain=payload.cold_chain,
        is_active=True,
    )
    article_repository.create(db, row)
    db.commit()
    db.refresh(row)
    return ArticleRead.model_validate(row)


def update_article(db: Session, article_id: int, payload: ArticleUpdate) -> ArticleRead:
    row = get_article_or_404(db, article_id)

    his_article_id = _normalize_his_id(payload.his_article_id)
    name = _normalize_name(payload.name)
    if not his_article_id:
        raise AppException("HIS article ID is required.", status_code=400)
    if not name:
        raise AppException("Article name is required.", status_code=400)

    existing = article_repository.get_by_his_article_id(db, his_article_id)
    if existing is not None and existing.id != row.id:
        raise AppException(f"Article with HIS ID '{his_article_id}' already exists.", status_code=409)

    row.his_article_id = his_article_id
    row.name = name
    row.family_code = payload.family_code
    row.lot = _normalize_optional_text(payload.lot)
    row.date_permp = payload.date_permp
    row.date_1er_entree = payload.date_1er_entree
    row.stock = payload.stock
    row.pareto_classification = _normalize_pareto(payload.pareto_classification)
    row.atc = _normalize_optional_text(payload.atc)
    row.cold_chain = payload.cold_chain
    if payload.is_active is not None:
        row.is_active = payload.is_active

    db.commit()
    db.refresh(row)
    return ArticleRead.model_validate(row)


def soft_delete_article(db: Session, article_id: int) -> None:
    row = get_article_or_404(db, article_id)
    row.is_active = False
    db.commit()


def _normalize_period(period: str) -> str:
    value = period.strip().lower()
    if value not in {"daily", "weekly", "monthly"}:
        raise AppException("Invalid period. Expected: daily, weekly, or monthly.", status_code=400)
    return value


def _resolve_range(
    start_date: date | None,
    end_date: date | None,
    *,
    default_end_date: date | None = None,
) -> tuple[date, date]:
    today = date.today()
    resolved_end = end_date or default_end_date or today
    resolved_start = start_date or (resolved_end - timedelta(days=14))
    if resolved_start > resolved_end:
        raise AppException("start_date must be before or equal to end_date.", status_code=400)
    return resolved_start, resolved_end


def _build_his_article_id_aliases(his_article_id: str) -> list[str]:
    base = his_article_id.strip()
    aliases = {base}
    try:
        numeric_value = int(float(base))
        aliases.add(str(numeric_value))
        aliases.add(f"{numeric_value}.0")
    except (ValueError, TypeError):
        pass
    return sorted(aliases)


def _period_start(value: date, period: str) -> date:
    if period == "monthly":
        return date(value.year, value.month, 1)
    if period == "weekly":
        return value - timedelta(days=value.weekday())
    return value


def _next_period_start(value: date, period: str) -> date:
    if period == "monthly":
        if value.month == 12:
            return date(value.year + 1, 1, 1)
        return date(value.year, value.month + 1, 1)
    if period == "weekly":
        return value + timedelta(days=7)
    return value + timedelta(days=1)


def _build_period_buckets(start_date: date, end_date: date, period: str) -> list[date]:
    buckets: list[date] = []
    current = _period_start(start_date, period)
    while current <= end_date:
        buckets.append(current)
        current = _next_period_start(current, period)
    return buckets


def get_article_consumption_dashboard(
    db: Session,
    *,
    article_id: int,
    start_date: date | None,
    end_date: date | None,
    period: str,
) -> ArticleConsumptionDashboard:
    article = get_article_or_404(db, article_id)
    normalized_period = _normalize_period(period)
    his_article_id_aliases = _build_his_article_id_aliases(article.his_article_id)
    available_start, available_end = article_repository.get_daily_consumptions_bounds_by_his_article_ids(
        db,
        his_article_ids=his_article_id_aliases,
    )
    resolved_start, resolved_end = _resolve_range(
        start_date,
        end_date,
        default_end_date=available_end,
    )

    consumptions = article_repository.list_daily_consumptions_by_his_article_ids(
        db,
        his_article_ids=his_article_id_aliases,
        start_date=resolved_start,
        end_date=resolved_end,
    )

    by_bucket: dict[date, Decimal] = defaultdict(lambda: Decimal("0"))
    unique_services: set[int] = set()
    active_days: set[date] = set()
    total_quantity = Decimal("0")

    rows: list[ArticleConsumptionTableRow] = []
    for row in consumptions:
        bucket = _period_start(row["consumption_date"], normalized_period)
        quantity = Decimal(row["total_quantity"] or 0)
        by_bucket[bucket] += quantity
        total_quantity += quantity
        active_days.add(row["consumption_date"])
        if row["service_id"] is not None:
            unique_services.add(int(row["service_id"]))
        rows.append(
            ArticleConsumptionTableRow(
                idarticulo=row["idarticulo"] or article.his_article_id,
                consumption_date=row["consumption_date"],
                article_name=row["article_name"],
                total_quantity=quantity,
            )
        )

    chart = [
        ArticleConsumptionChartPoint(
            bucket_date=bucket,
            quantity=by_bucket.get(bucket, Decimal("0")),
        )
        for bucket in _build_period_buckets(resolved_start, resolved_end, normalized_period)
    ]

    return ArticleConsumptionDashboard(
        article_id=article.id,
        his_article_id=article.his_article_id,
        article_name=article.name,
        period=normalized_period,
        start_date=resolved_start,
        end_date=resolved_end,
        consumption_count=len(consumptions),
        total_quantity=total_quantity,
        unique_services_count=len(unique_services),
        active_days_count=len(active_days),
        chart=chart,
        rows=rows[:200],
        available_start_date=available_start,
        available_end_date=available_end,
    )
