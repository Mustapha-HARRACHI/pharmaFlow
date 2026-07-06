from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Sequence

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import Article, Commercial, Consommation, Depot, Prevision


FAMILY_900 = 900


@dataclass(frozen=True)
class InventoryAggregate:
    total_articles: int
    family_900_articles: int
    commercial_lines: int
    unlinked_commercial_lines: int
    stock_total: Decimal
    stock_value_total: Decimal


@dataclass(frozen=True)
class ConsumptionAggregate:
    total_quantity: Decimal
    last_12_months_quantity: Decimal
    historical_value: Decimal


@dataclass(frozen=True)
class ForecastCacheAggregate:
    forecast_cache_rows: int
    latest_forecast_at: datetime | None


@dataclass(frozen=True)
class DemandState:
    article_id: int
    nomenclature: str
    dci: str
    famille_code: int
    consumption_count: int
    consumption_total: Decimal
    last_consumption_date: date | None
    positive_weeks: int


@dataclass(frozen=True)
class DashboardConsumptionRow:
    date_consommation: date
    qte: Decimal


@dataclass(frozen=True)
class MonthlyConsumptionRow:
    month: str
    quantity: Decimal


@dataclass(frozen=True)
class MonthlyConsumptionValueRow:
    month: str
    quantity: Decimal
    value: Decimal


@dataclass(frozen=True)
class ArticleValueAggregate:
    article_id: int
    nomenclature: str
    famille_code: int
    commercial_lines: int
    stock_quantity: Decimal
    stock_value: Decimal
    unit_price: Decimal
    consumption_quantity: Decimal
    consumption_value: Decimal


@dataclass(frozen=True)
class StockValueRow:
    article_id: int
    nomenclature: str
    stock_quantity: Decimal
    stock_value: Decimal


@dataclass(frozen=True)
class DepotStockRow:
    depot: str
    stock_quantity: Decimal
    stock_value: Decimal


@dataclass(frozen=True)
class ExpiryHorizonAggregate:
    expired_or_due: int
    less_30_days: int
    between_30_90_days: int
    more_90_days: int
    missing_expiry: int


@dataclass(frozen=True)
class DashboardCommercialLine:
    article_id: int
    idarticulo: int
    articulo: str
    stock: int
    prix: Decimal
    lot: str | None
    date_peremption: date | None
    code_depot: int
    depot_label: str | None


def get_reference_date(db: Session) -> date | None:
    return db.scalar(select(func.max(Consommation.date_consommation)))


def get_inventory_aggregate(db: Session) -> InventoryAggregate:
    article_row = db.execute(
        select(
            func.count(Article.id_article).label("total_articles"),
            func.coalesce(
                func.sum(case((Article.famille_code == FAMILY_900, 1), else_=0)),
                0,
            ).label("family_900_articles"),
        )
    ).one()
    commercial_row = db.execute(
        select(
            func.count(Commercial.idarticulo).label("commercial_lines"),
            func.coalesce(
                func.sum(case((Commercial.id_article.is_(None), 1), else_=0)),
                0,
            ).label("unlinked_commercial_lines"),
            func.coalesce(func.sum(Commercial.stock), 0).label("stock_total"),
            func.coalesce(
                func.sum(Commercial.stock * Commercial.prix),
                Decimal("0"),
            ).label("stock_value_total"),
        )
    ).one()

    return InventoryAggregate(
        total_articles=int(article_row.total_articles or 0),
        family_900_articles=int(article_row.family_900_articles or 0),
        commercial_lines=int(commercial_row.commercial_lines or 0),
        unlinked_commercial_lines=int(
            commercial_row.unlinked_commercial_lines or 0
        ),
        stock_total=Decimal(str(commercial_row.stock_total or 0)),
        stock_value_total=Decimal(str(commercial_row.stock_value_total or 0)),
    )


def get_consumption_aggregate(
    db: Session,
    *,
    reference_date: date | None,
    period_start: date | None,
) -> ConsumptionAggregate:
    total_quantity = db.scalar(
        select(func.coalesce(func.sum(Consommation.qte), Decimal("0")))
    )
    last_12_months_quantity = Decimal("0")
    if reference_date is not None and period_start is not None:
        last_12_months_quantity = Decimal(
            str(
                db.scalar(
                    select(
                        func.coalesce(
                            func.sum(Consommation.qte),
                            Decimal("0"),
                        )
                    ).where(
                        Consommation.date_consommation >= period_start,
                        Consommation.date_consommation <= reference_date,
                    )
                )
                or 0
            )
        )

    article_values = _article_value_selectable()
    historical_value = db.scalar(
        select(func.coalesce(func.sum(article_values.c.consumption_value), Decimal("0")))
        .select_from(article_values)
    )

    return ConsumptionAggregate(
        total_quantity=Decimal(str(total_quantity or 0)),
        last_12_months_quantity=last_12_months_quantity,
        historical_value=Decimal(str(historical_value or 0)),
    )


def list_monthly_consumption(
    db: Session,
    *,
    reference_date: date | None,
    period_start: date | None,
) -> list[MonthlyConsumptionRow]:
    if reference_date is None or period_start is None:
        return []

    month_bucket = _month_bucket_expression(db).label("month")
    statement = (
        select(
            month_bucket,
            func.coalesce(func.sum(Consommation.qte), Decimal("0")).label(
                "quantity"
            ),
        )
        .where(
            Consommation.date_consommation >= period_start,
            Consommation.date_consommation <= reference_date,
        )
        .group_by(month_bucket)
        .order_by(month_bucket.asc())
    )
    quantities_by_month = {
        str(row.month): Decimal(str(row.quantity or 0))
        for row in db.execute(statement)
    }
    return [
        MonthlyConsumptionRow(
            month=month.strftime("%Y-%m"),
            quantity=quantities_by_month.get(
                month.strftime("%Y-%m"),
                Decimal("0"),
            ),
        )
        for month in _calendar_months(period_start, reference_date)
    ]


def list_monthly_consumption_values(
    db: Session,
    *,
    reference_date: date | None,
) -> list[MonthlyConsumptionValueRow]:
    if reference_date is None:
        return []

    period_start = db.scalar(select(func.min(Consommation.date_consommation)))
    if period_start is None:
        return []

    commercial_values = _commercial_value_subquery()
    unit_price = _unit_price_expression(commercial_values)
    month_bucket = _month_bucket_expression(db).label("month")
    statement = (
        select(
            month_bucket,
            func.coalesce(func.sum(Consommation.qte), Decimal("0")).label("quantity"),
            func.coalesce(func.sum(Consommation.qte * unit_price), Decimal("0")).label("value"),
        )
        .select_from(Consommation)
        .join(
            Article,
            (Consommation.famille_code == Article.famille_code)
            & (Consommation.article == Article.nomenclature),
        )
        .outerjoin(
            commercial_values,
            commercial_values.c.article_id == Article.id_article,
        )
        .where(Consommation.date_consommation <= reference_date)
        .group_by(month_bucket)
        .order_by(month_bucket.asc())
    )
    rows_by_month = {
        str(row.month): (
            Decimal(str(row.quantity or 0)),
            Decimal(str(row.value or 0)),
        )
        for row in db.execute(statement)
    }
    return [
        MonthlyConsumptionValueRow(
            month=month.strftime("%Y-%m"),
            quantity=rows_by_month.get(month.strftime("%Y-%m"), (Decimal("0"), Decimal("0")))[0],
            value=rows_by_month.get(month.strftime("%Y-%m"), (Decimal("0"), Decimal("0")))[1],
        )
        for month in _calendar_months(period_start, reference_date)
    ]


def list_article_value_aggregates(db: Session) -> list[ArticleValueAggregate]:
    article_values = _article_value_selectable()
    statement = select(article_values).order_by(article_values.c.article_id.asc())
    return [
        ArticleValueAggregate(
            article_id=int(row.article_id),
            nomenclature=row.nomenclature,
            famille_code=int(row.famille_code),
            commercial_lines=int(row.commercial_lines or 0),
            stock_quantity=Decimal(str(row.stock_quantity or 0)),
            stock_value=Decimal(str(row.stock_value or 0)),
            unit_price=Decimal(str(row.unit_price or 0)),
            consumption_quantity=Decimal(str(row.consumption_quantity or 0)),
            consumption_value=Decimal(str(row.consumption_value or 0)),
        )
        for row in db.execute(statement)
    ]


def list_family_900_demand_states(db: Session) -> list[DemandState]:
    return _list_demand_states(db, famille_code=FAMILY_900)


def list_article_demand_states(db: Session) -> list[DemandState]:
    return _list_demand_states(db, famille_code=None)


def _list_demand_states(
    db: Session,
    *,
    famille_code: int | None,
) -> list[DemandState]:
    week_bucket = _week_bucket_expression(db)
    positive_week = case(
        (Consommation.qte > 0, week_bucket),
        else_=None,
    )
    statement = (
        select(
            Article.id_article,
            Article.nomenclature,
            Article.dci,
            Article.famille_code,
            func.count(Consommation.id_consommation).label("consumption_count"),
            func.coalesce(
                func.sum(Consommation.qte),
                Decimal("0"),
            ).label("consumption_total"),
            func.max(Consommation.date_consommation).label(
                "last_consumption_date"
            ),
            func.count(func.distinct(positive_week)).label("positive_weeks"),
        )
        .outerjoin(
            Consommation,
            (Consommation.famille_code == Article.famille_code)
            & (Consommation.article == Article.nomenclature),
        )
        .group_by(
            Article.id_article,
            Article.nomenclature,
            Article.dci,
            Article.famille_code,
        )
        .order_by(Article.id_article.asc())
    )
    if famille_code is not None:
        statement = statement.where(Article.famille_code == famille_code)
    return [
        DemandState(
            article_id=int(row.id_article),
            nomenclature=row.nomenclature,
            dci=row.dci,
            famille_code=int(row.famille_code),
            consumption_count=int(row.consumption_count or 0),
            consumption_total=Decimal(str(row.consumption_total or 0)),
            last_consumption_date=row.last_consumption_date,
            positive_weeks=int(row.positive_weeks or 0),
        )
        for row in db.execute(statement)
    ]


def get_forecast_cache_aggregate(db: Session) -> ForecastCacheAggregate:
    row = db.execute(
        select(
            func.count(Prevision.id_prevision).label("forecast_cache_rows"),
            func.max(Prevision.created_at).label("latest_forecast_at"),
        )
    ).one()
    return ForecastCacheAggregate(
        forecast_cache_rows=int(row.forecast_cache_rows or 0),
        latest_forecast_at=row.latest_forecast_at,
    )


def list_previsions_for_articles(
    db: Session,
    article_ids: Sequence[int],
) -> list[Prevision]:
    if not article_ids:
        return []
    statement = (
        select(Prevision)
        .where(Prevision.id_article.in_(article_ids))
        .order_by(
            Prevision.id_article.asc(),
            Prevision.model_name.asc(),
            Prevision.week_start.asc(),
        )
    )
    return list(db.scalars(statement))


def list_consumptions_for_articles(
    db: Session,
    article_ids: Sequence[int],
) -> dict[int, list[DashboardConsumptionRow]]:
    if not article_ids:
        return {}

    statement = (
        select(
            Article.id_article,
            Consommation.date_consommation,
            Consommation.qte,
        )
        .join(
            Consommation,
            (Consommation.famille_code == Article.famille_code)
            & (Consommation.article == Article.nomenclature),
        )
        .where(Article.id_article.in_(article_ids))
        .order_by(
            Article.id_article.asc(),
            Consommation.date_consommation.asc(),
            Consommation.id_consommation.asc(),
        )
    )
    rows_by_article: dict[int, list[DashboardConsumptionRow]] = {
        article_id: [] for article_id in article_ids
    }
    for article_id, consumption_date, quantity in db.execute(statement):
        rows_by_article[int(article_id)].append(
            DashboardConsumptionRow(
                date_consommation=consumption_date,
                qte=Decimal(str(quantity or 0)),
            )
        )
    return rows_by_article


def list_commercial_lines_for_articles(
    db: Session,
    article_ids: Sequence[int],
) -> dict[int, list[DashboardCommercialLine]]:
    if not article_ids:
        return {}

    statement = (
        select(
            Commercial.id_article,
            Commercial.idarticulo,
            Commercial.articulo,
            Commercial.stock,
            Commercial.prix,
            Commercial.lot,
            Commercial.date_peremption,
            Commercial.code_depot,
            Depot.depot.label("depot_label"),
        )
        .outerjoin(Depot, Depot.code_depot == Commercial.code_depot)
        .where(
            Commercial.id_article.is_not(None),
            Commercial.id_article.in_(article_ids),
        )
        .order_by(Commercial.id_article.asc(), Commercial.idarticulo.asc())
    )
    rows_by_article: dict[int, list[DashboardCommercialLine]] = {
        article_id: [] for article_id in article_ids
    }
    for row in db.execute(statement):
        if row.id_article is None:
            continue
        article_id = int(row.id_article)
        rows_by_article.setdefault(article_id, []).append(
            DashboardCommercialLine(
                article_id=article_id,
                idarticulo=int(row.idarticulo),
                articulo=row.articulo,
                stock=int(row.stock or 0),
                prix=Decimal(str(row.prix or 0)),
                lot=row.lot,
                date_peremption=row.date_peremption,
                code_depot=int(row.code_depot),
                depot_label=row.depot_label,
            )
        )
    return rows_by_article


def get_expiry_horizon_aggregate(
    db: Session,
    *,
    reference_date: date | None,
    thirty_day_date: date | None,
    ninety_day_date: date | None,
) -> ExpiryHorizonAggregate:
    missing_expiry = int(
        db.scalar(
            select(func.count(Commercial.idarticulo)).where(
                Commercial.date_peremption.is_(None)
            )
        )
        or 0
    )
    if (
        reference_date is None
        or thirty_day_date is None
        or ninety_day_date is None
    ):
        return ExpiryHorizonAggregate(
            expired_or_due=0,
            less_30_days=0,
            between_30_90_days=0,
            more_90_days=0,
            missing_expiry=missing_expiry,
        )

    row = db.execute(
        select(
            func.coalesce(
                func.sum(
                    case(
                        (Commercial.date_peremption <= reference_date, 1),
                        else_=0,
                    )
                ),
                0,
            ).label("expired_or_due"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Commercial.date_peremption > reference_date)
                            & (Commercial.date_peremption <= thirty_day_date),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("less_30_days"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Commercial.date_peremption > thirty_day_date)
                            & (Commercial.date_peremption <= ninety_day_date),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("between_30_90_days"),
            func.coalesce(
                func.sum(
                    case(
                        (Commercial.date_peremption > ninety_day_date, 1),
                        else_=0,
                    )
                ),
                0,
            ).label("more_90_days"),
        )
    ).one()
    return ExpiryHorizonAggregate(
        expired_or_due=int(row.expired_or_due or 0),
        less_30_days=int(row.less_30_days or 0),
        between_30_90_days=int(row.between_30_90_days or 0),
        more_90_days=int(row.more_90_days or 0),
        missing_expiry=missing_expiry,
    )


def list_top_stock_value(
    db: Session,
    *,
    limit: int = 10,
) -> list[StockValueRow]:
    stock_quantity = func.coalesce(
        func.sum(Commercial.stock),
        0,
    ).label("stock_quantity")
    stock_value = func.coalesce(
        func.sum(Commercial.stock * Commercial.prix),
        Decimal("0"),
    ).label("stock_value")
    statement = (
        select(
            Article.id_article,
            Article.nomenclature,
            stock_quantity,
            stock_value,
        )
        .join(Commercial, Commercial.id_article == Article.id_article)
        .group_by(Article.id_article, Article.nomenclature)
        .order_by(stock_value.desc(), Article.id_article.asc())
        .limit(max(0, limit))
    )
    return [
        StockValueRow(
            article_id=int(row.id_article),
            nomenclature=row.nomenclature,
            stock_quantity=Decimal(str(row.stock_quantity or 0)),
            stock_value=Decimal(str(row.stock_value or 0)),
        )
        for row in db.execute(statement)
    ]


def list_stock_by_depot(
    db: Session,
    *,
    limit: int = 10,
) -> list[DepotStockRow]:
    stock_quantity = func.coalesce(
        func.sum(Commercial.stock),
        0,
    ).label("stock_quantity")
    stock_value = func.coalesce(
        func.sum(Commercial.stock * Commercial.prix),
        Decimal("0"),
    ).label("stock_value")
    statement = (
        select(
            Depot.depot,
            stock_quantity,
            stock_value,
        )
        .join(Commercial, Commercial.code_depot == Depot.code_depot)
        .group_by(Depot.code_depot, Depot.depot)
        .order_by(stock_value.desc(), Depot.code_depot.asc())
        .limit(max(0, limit))
    )
    return [
        DepotStockRow(
            depot=row.depot,
            stock_quantity=Decimal(str(row.stock_quantity or 0)),
            stock_value=Decimal(str(row.stock_value or 0)),
        )
        for row in db.execute(statement)
    ]


def _commercial_value_subquery():
    return (
        select(
            Commercial.id_article.label("article_id"),
            func.count(Commercial.idarticulo).label("commercial_lines"),
            func.coalesce(func.sum(Commercial.stock), 0).label("stock_quantity"),
            func.coalesce(
                func.sum(Commercial.stock * Commercial.prix),
                Decimal("0"),
            ).label("stock_value"),
            func.coalesce(func.avg(Commercial.prix), Decimal("0")).label("average_price"),
        )
        .where(Commercial.id_article.is_not(None))
        .group_by(Commercial.id_article)
        .subquery()
    )


def _consumption_value_subquery():
    return (
        select(
            Article.id_article.label("article_id"),
            func.coalesce(func.sum(Consommation.qte), Decimal("0")).label("consumption_quantity"),
        )
        .select_from(Article)
        .join(
            Consommation,
            (Consommation.famille_code == Article.famille_code)
            & (Consommation.article == Article.nomenclature),
        )
        .group_by(Article.id_article)
        .subquery()
    )


def _unit_price_expression(commercial_values):
    return case(
        (
            commercial_values.c.stock_quantity > 0,
            commercial_values.c.stock_value / commercial_values.c.stock_quantity,
        ),
        else_=func.coalesce(commercial_values.c.average_price, Decimal("0")),
    )


def _article_value_selectable():
    commercial_values = _commercial_value_subquery()
    consumption_values = _consumption_value_subquery()
    stock_quantity = func.coalesce(commercial_values.c.stock_quantity, 0)
    stock_value = func.coalesce(commercial_values.c.stock_value, Decimal("0"))
    unit_price = _unit_price_expression(commercial_values)
    consumption_quantity = func.coalesce(
        consumption_values.c.consumption_quantity,
        Decimal("0"),
    )
    return (
        select(
            Article.id_article.label("article_id"),
            Article.nomenclature.label("nomenclature"),
            Article.famille_code.label("famille_code"),
            func.coalesce(commercial_values.c.commercial_lines, 0).label("commercial_lines"),
            stock_quantity.label("stock_quantity"),
            stock_value.label("stock_value"),
            unit_price.label("unit_price"),
            consumption_quantity.label("consumption_quantity"),
            (consumption_quantity * unit_price).label("consumption_value"),
        )
        .outerjoin(
            commercial_values,
            commercial_values.c.article_id == Article.id_article,
        )
        .outerjoin(
            consumption_values,
            consumption_values.c.article_id == Article.id_article,
        )
        .subquery()
    )


def _week_bucket_expression(db: Session):
    if db.get_bind().dialect.name == "sqlite":
        return func.strftime("%Y-%W", Consommation.date_consommation)
    return func.date_trunc("week", Consommation.date_consommation)


def _month_bucket_expression(db: Session):
    if db.get_bind().dialect.name == "sqlite":
        return func.strftime("%Y-%m", Consommation.date_consommation)
    return func.to_char(
        func.date_trunc("month", Consommation.date_consommation),
        "YYYY-MM",
    )


def _calendar_months(period_start: date, reference_date: date) -> list[date]:
    months: list[date] = []
    current = date(period_start.year, period_start.month, 1)
    final = date(reference_date.year, reference_date.month, 1)
    while current <= final:
        months.append(current)
        current = date(
            current.year + (current.month == 12),
            current.month % 12 + 1,
            1,
        )
    return months
