from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.prevision import Prevision


@dataclass(frozen=True)
class ForecastRow:
    week_start: date
    week_end: date
    qte_prevue: Decimal


def save_previsions(
    db: Session,
    *,
    id_article: int,
    model_name: str,
    classe: str,
    history_until_week_end: date,
    source_consumption_count: int,
    source_consumption_total_qte: Decimal,
    stock_securite: Decimal,
    point_cmd: Decimal,
    forecast_rows: Sequence[ForecastRow],
) -> list[Prevision]:
    if not forecast_rows:
        raise ValueError("At least one forecast row is required.")
    week_starts = [row.week_start for row in forecast_rows]
    if len(week_starts) != len(set(week_starts)):
        raise ValueError("Forecast week starts must be unique.")

    previsions = [
        Prevision(
            id_article=id_article,
            week_start=row.week_start,
            week_end=row.week_end,
            qte_prevue=row.qte_prevue,
            model_name=model_name,
            classe=classe,
            history_until_week_end=history_until_week_end,
            source_consumption_count=source_consumption_count,
            source_consumption_total_qte=source_consumption_total_qte,
            stock_securite=stock_securite,
            point_cmd=point_cmd,
        )
        for row in forecast_rows
    ]
    db.add_all(previsions)
    db.flush()
    return previsions


def list_previsions_by_source_signature(
    db: Session,
    *,
    id_article: int,
    model_name: str,
    history_until_week_end: date,
    source_consumption_count: int,
    source_consumption_total_qte: Decimal,
) -> list[Prevision]:
    statement = (
        select(Prevision)
        .where(
            Prevision.id_article == id_article,
            Prevision.model_name == model_name,
            Prevision.history_until_week_end == history_until_week_end,
            Prevision.source_consumption_count == source_consumption_count,
            Prevision.source_consumption_total_qte == source_consumption_total_qte,
        )
        .order_by(Prevision.week_start.asc())
    )
    return list(db.scalars(statement))


def get_valid_cached_previsions(
    db: Session,
    *,
    id_article: int,
    model_name: str,
    history_until_week_end: date,
    source_consumption_count: int,
    source_consumption_total_qte: Decimal,
    expected_week_starts: Sequence[date],
) -> list[Prevision]:
    if not expected_week_starts:
        return []

    previsions = list_previsions_by_source_signature(
        db,
        id_article=id_article,
        model_name=model_name,
        history_until_week_end=history_until_week_end,
        source_consumption_count=source_consumption_count,
        source_consumption_total_qte=source_consumption_total_qte,
    )
    previsions_by_week_start = {
        row.week_start: row
        for row in previsions
    }
    if any(
        week_start not in previsions_by_week_start
        for week_start in expected_week_starts
    ):
        return []
    return [
        previsions_by_week_start[week_start]
        for week_start in expected_week_starts
    ]
