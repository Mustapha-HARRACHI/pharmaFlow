from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from threading import Lock, Thread
from typing import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import SessionLocal
from app.models import Consommation, Prevision
from app.repositories import article_repository, dashboard_repository, risk_repository
from app.repositories.dashboard_repository import DemandState
from app.services import forecast_service, risk_cache_state
from app.services.demand_analysis_service import (
    MIN_POSITIVE_WEEKS_FOR_FORECAST,
    get_week_bounds,
)
from app.utils.logger import get_logger


MIN_VALID_CACHE_WEEKS = 52
MAX_BACKGROUND_STEPS = 10_000

logger = get_logger(__name__)
_coverage_lock = Lock()
_runner_lock = Lock()


@dataclass(frozen=True)
class CoverageStatus:
    forecastable_articles: int
    cached_articles: int
    risk_cached_articles: int
    coverage_percent: int
    complete: bool
    running: bool
    has_articles: bool
    has_consumptions: bool
    message: str
    forecast_coverage_complete: bool = False
    risk_cache_ready: bool = False
    risk_cache_count: int = 0
    risk_cache_status: str = "empty"
    risk_cache_error: str | None = None


@dataclass(frozen=True)
class CoverageRunResult:
    status: CoverageStatus
    started: bool
    generated_articles: int
    skipped_articles: int


def get_coverage_status(db: Session) -> CoverageStatus:
    forecastable_states = _forecastable_states(db)
    valid_cache_by_article = _valid_forecast_cache_by_article(db, forecastable_states)
    forecastable_article_ids = [state.article_id for state in forecastable_states]
    expected_versions = _coverage_versions(valid_cache_by_article)
    cached_versions = risk_repository.get_cached_risk_versions(
        db,
        forecastable_article_ids,
    )
    line_complete_ids = (
        risk_repository.get_cached_risk_line_complete_article_ids(
            db,
            forecastable_article_ids,
        )
        if hasattr(db, "execute")
        else set(cached_versions)
    )
    risk_cache_count = len(cached_versions)
    risk_cached_count = sum(
        1
        for article_id, version in expected_versions.items()
        if (
            cached_versions.get(article_id) == version
            and article_id in line_complete_ids
        )
    )
    forecastable_count = len(forecastable_states)
    cached_count = len(valid_cache_by_article)
    has_articles = article_repository.count_articles(db) > 0
    has_consumptions = _has_consumptions(db)
    forecast_coverage_complete = (
        has_articles
        and has_consumptions
        and forecastable_count > 0
        and cached_count >= forecastable_count
    )
    risk_cache_ready = (
        forecast_coverage_complete
        and risk_cached_count >= forecastable_count
    )
    risk_cache_error = (
        risk_cache_state.get_error()
        if forecast_coverage_complete and not risk_cache_ready
        else None
    )
    return CoverageStatus(
        forecastable_articles=forecastable_count,
        cached_articles=cached_count,
        risk_cached_articles=risk_cached_count,
        risk_cache_ready=risk_cache_ready,
        risk_cache_count=risk_cache_count,
        risk_cache_status=_risk_cache_status(
            forecast_coverage_complete=forecast_coverage_complete,
            forecastable_count=forecastable_count,
            risk_cache_count=risk_cache_count,
            risk_cached_count=risk_cached_count,
            risk_cache_running=risk_cache_state.is_running(),
            risk_cache_error=risk_cache_error,
        ),
        coverage_percent=_coverage_percent(cached_count, forecastable_count),
        complete=risk_cache_ready,
        running=(
            _coverage_lock.locked()
            or _runner_lock.locked()
            or risk_cache_state.is_running()
        ),
        has_articles=has_articles,
        has_consumptions=has_consumptions,
        forecast_coverage_complete=forecast_coverage_complete,
        message=_status_message(
            has_articles=has_articles,
            has_consumptions=has_consumptions,
            forecastable_count=forecastable_count,
            cached_count=cached_count,
            risk_cached_count=risk_cached_count,
            risk_cache_error=risk_cache_error,
            risk_cache_running=risk_cache_state.is_running(),
        ),
        risk_cache_error=risk_cache_error,
    )


def ensure_coverage_step(
    db: Session,
    *,
    max_articles: int = 1,
    refresh_risk_cache_when_complete: bool = True,
) -> CoverageRunResult:
    if not _coverage_lock.acquire(blocking=False):
        return CoverageRunResult(
            status=get_coverage_status(db),
            started=False,
            generated_articles=0,
            skipped_articles=0,
        )

    generated = 0
    skipped = 0
    try:
        if article_repository.count_articles(db) <= 0 or not _has_consumptions(db):
            return CoverageRunResult(
                status=get_coverage_status(db),
                started=False,
                generated_articles=0,
                skipped_articles=0,
            )

        forecastable_states = _forecastable_states(db)
        valid_cache_by_article = _valid_forecast_cache_by_article(
            db,
            forecastable_states,
        )
        missing_states = [
            state
            for state in forecastable_states
            if state.article_id not in valid_cache_by_article
        ]
        for state in missing_states[:max(0, max_articles)]:
            try:
                forecast = forecast_service.forecast_article(
                    db,
                    state.article_id,
                    horizon_mode="next_year",
                )
                if not forecast.from_cache:
                    generated += 1
            except Exception:
                skipped += 1
                logger.exception(
                    "Coverage step skipped article_id=%s",
                    state.article_id,
                )

        if refresh_risk_cache_when_complete:
            refreshed_status = get_coverage_status(db)
            if (
                refreshed_status.has_articles
                and refreshed_status.has_consumptions
                and refreshed_status.forecastable_articles > 0
                and refreshed_status.cached_articles
                >= refreshed_status.forecastable_articles
                and refreshed_status.risk_cached_articles
                < refreshed_status.forecastable_articles
            ):
                from app.services import risk_service

                risk_service.ensure_risk_cache(
                    db,
                    run_in_background=False,
                )

        return CoverageRunResult(
            status=get_coverage_status(db),
            started=bool(missing_states),
            generated_articles=generated,
            skipped_articles=skipped,
        )
    finally:
        _coverage_lock.release()


def ensure_coverage_started(db: Session) -> CoverageRunResult:
    return ensure_coverage_step(
        db,
        max_articles=1,
        refresh_risk_cache_when_complete=True,
    )


def request_coverage_background_run(db: Session) -> bool:
    """Start a non-blocking coverage runner when there is pending work."""

    status = get_coverage_status(db)
    if not _has_pending_background_work(status):
        return False
    if not _runner_lock.acquire(blocking=False):
        return False

    try:
        session_factory = sessionmaker(bind=db.get_bind())
        thread = Thread(
            target=_run_coverage_to_completion_locked,
            kwargs={"session_factory": session_factory},
            name="pharmaflow-coverage-runner",
            daemon=True,
        )
        thread.start()
        return True
    except Exception:
        _runner_lock.release()
        raise


def run_coverage_to_completion(
    *,
    max_steps: int = MAX_BACKGROUND_STEPS,
    session_factory: Callable[[], Session] = SessionLocal,
) -> None:
    if not _runner_lock.acquire(blocking=False):
        return
    _run_coverage_to_completion_locked(
        max_steps=max_steps,
        session_factory=session_factory,
    )


def get_forecastable_states(db: Session) -> list[DemandState]:
    return _forecastable_states(db)


def get_valid_forecast_cache_versions(db: Session) -> dict[int, str]:
    states = _forecastable_states(db)
    return _coverage_versions(_valid_forecast_cache_by_article(db, states))


def _run_coverage_to_completion_locked(
    *,
    max_steps: int = MAX_BACKGROUND_STEPS,
    session_factory: Callable[[], Session] = SessionLocal,
) -> None:
    try:
        for _ in range(max_steps):
            with session_factory() as db:
                before = get_coverage_status(db)
                if not _has_pending_background_work(before):
                    return

                result = ensure_coverage_step(
                    db,
                    max_articles=1,
                    refresh_risk_cache_when_complete=True,
                )
                after = result.status
                if after.complete:
                    return
                if (
                    after.cached_articles == before.cached_articles
                    and after.risk_cached_articles == before.risk_cached_articles
                    and result.skipped_articles > 0
                ):
                    logger.warning(
                        "Coverage runner stopped after a step without progress."
                    )
                    return

        logger.warning(
            "Coverage runner stopped after reaching max_steps=%s.",
            max_steps,
        )
    except Exception:
        logger.exception("Coverage runner failed.")
    finally:
        _runner_lock.release()


def _has_pending_background_work(status: CoverageStatus) -> bool:
    return (
        status.has_articles
        and status.has_consumptions
        and status.forecastable_articles > 0
        and not status.complete
    )


def _forecastable_states(db: Session) -> list[DemandState]:
    return [
        state
        for state in dashboard_repository.list_family_900_demand_states(db)
        if state.positive_weeks >= MIN_POSITIVE_WEEKS_FOR_FORECAST
    ]


def _valid_forecast_cache_by_article(
    db: Session,
    states: list[DemandState],
) -> dict[int, list[Prevision]]:
    previsions = dashboard_repository.list_previsions_for_articles(
        db,
        [state.article_id for state in states],
    )
    rows_by_signature: dict[
        tuple[int, str, date, int, Decimal],
        list[Prevision],
    ] = defaultdict(list)
    for row in previsions:
        rows_by_signature[
            (
                row.id_article,
                row.model_name,
                row.history_until_week_end,
                row.source_consumption_count,
                Decimal(str(row.source_consumption_total_qte)),
            )
        ].append(row)

    valid_by_article: dict[int, list[Prevision]] = {}
    for state in states:
        if state.last_consumption_date is None:
            continue
        _, history_until_week_end = get_week_bounds(state.last_consumption_date)
        for signature, rows in rows_by_signature.items():
            if (
                signature[0] != state.article_id
                or signature[2] != history_until_week_end
                or signature[3] != state.consumption_count
                or signature[4] != state.consumption_total
            ):
                continue
            contiguous_rows = _contiguous_cache_rows(
                sorted(rows, key=lambda item: item.week_start),
                history_until_week_end=history_until_week_end,
            )
            if len(contiguous_rows) >= MIN_VALID_CACHE_WEEKS:
                valid_by_article[state.article_id] = contiguous_rows
                break
    return valid_by_article


def _coverage_versions(
    valid_cache_by_article: dict[int, list[Prevision]],
) -> dict[int, str]:
    versions: dict[int, str] = {}
    for article_id, rows in valid_cache_by_article.items():
        if not rows:
            continue
        row = rows[0]
        versions[article_id] = "|".join(
            (
                row.model_name,
                row.history_until_week_end.isoformat(),
                str(row.source_consumption_count),
                str(Decimal(str(row.source_consumption_total_qte))),
            )
        )
    return versions


def _contiguous_cache_rows(
    rows: list[Prevision],
    *,
    history_until_week_end: date,
) -> list[Prevision]:
    expected_week_start = history_until_week_end + timedelta(days=1)
    contiguous: list[Prevision] = []
    for row in rows:
        if row.week_start != expected_week_start:
            continue
        if row.week_end != expected_week_start + timedelta(days=6):
            break
        contiguous.append(row)
        expected_week_start = expected_week_start + timedelta(weeks=1)
    return contiguous


def _has_consumptions(db: Session) -> bool:
    return bool(db.scalar(select(func.count(Consommation.id_consommation))) or 0)


def _coverage_percent(cached_count: int, total_count: int) -> int:
    if total_count <= 0:
        return 0
    return min(100, round((cached_count / total_count) * 100))


def _status_message(
    *,
    has_articles: bool,
    has_consumptions: bool,
    forecastable_count: int,
    cached_count: int,
    risk_cached_count: int,
    risk_cache_error: str | None,
    risk_cache_running: bool,
) -> str:
    if not has_articles:
        return "Aucun article disponible pour lancer la couverture."
    if not has_consumptions:
        return "Aucune consommation disponible pour lancer la couverture."
    if forecastable_count <= 0:
        return "Aucun article forecastable à couvrir."
    if cached_count < forecastable_count:
        return "Couverture prévisionnelle en attente ou partielle."
    if risk_cache_error:
        return f"Erreur de préparation du cache risques : {risk_cache_error}"
    if risk_cache_running:
        return "Préparation du cache risques en cours."
    if risk_cached_count < forecastable_count:
        return "Cache risques en attente ou partiel."
    return "Couverture prévisionnelle et cache risques complets."


def _risk_cache_status(
    *,
    forecast_coverage_complete: bool,
    forecastable_count: int,
    risk_cache_count: int,
    risk_cached_count: int,
    risk_cache_running: bool,
    risk_cache_error: str | None,
) -> str:
    if forecastable_count <= 0:
        return "empty"
    if not forecast_coverage_complete:
        return "building"
    if risk_cached_count >= forecastable_count:
        return "ready"
    if risk_cache_error:
        return "error"
    if risk_cache_running:
        return "building"
    if risk_cache_count <= 0:
        return "empty"
    return "stale"
