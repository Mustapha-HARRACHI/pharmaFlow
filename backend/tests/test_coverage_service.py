from __future__ import annotations

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pandas as pd

from app.schemas.imports import ImportAnalysisSummary, ImportClass, ImportStatus
from app.services import coverage_service, import_service


def _state(article_id: int) -> SimpleNamespace:
    return SimpleNamespace(
        article_id=article_id,
        nomenclature=f"PYTEST COVERAGE {article_id}",
        dci=f"DCI {article_id}",
        famille_code=900,
        consumption_count=5,
        consumption_total=Decimal("50.000"),
        last_consumption_date=date(2026, 2, 2),
        positive_weeks=5,
    )


def test_coverage_does_not_start_without_articles(monkeypatch) -> None:
    monkeypatch.setattr(
        coverage_service.article_repository,
        "count_articles",
        lambda _db: 0,
    )
    monkeypatch.setattr(coverage_service, "_has_consumptions", lambda _db: True)
    monkeypatch.setattr(coverage_service, "_forecastable_states", lambda _db: [])
    monkeypatch.setattr(
        coverage_service,
        "_valid_forecast_cache_by_article",
        lambda _db, _states: {},
    )
    monkeypatch.setattr(
        coverage_service.risk_repository,
        "get_cached_risk_versions",
        lambda _db, _ids: {},
    )

    result = coverage_service.ensure_coverage_step(object())

    assert result.started is False
    assert result.generated_articles == 0
    assert result.status.has_articles is False


def test_coverage_does_not_start_without_consumptions(monkeypatch) -> None:
    monkeypatch.setattr(
        coverage_service.article_repository,
        "count_articles",
        lambda _db: 3,
    )
    monkeypatch.setattr(coverage_service, "_has_consumptions", lambda _db: False)
    monkeypatch.setattr(coverage_service, "_forecastable_states", lambda _db: [])
    monkeypatch.setattr(
        coverage_service,
        "_valid_forecast_cache_by_article",
        lambda _db, _states: {},
    )
    monkeypatch.setattr(
        coverage_service.risk_repository,
        "get_cached_risk_versions",
        lambda _db, _ids: {},
    )

    result = coverage_service.ensure_coverage_step(object())

    assert result.started is False
    assert result.generated_articles == 0
    assert result.status.has_consumptions is False


def test_coverage_skips_heavy_forecast_when_already_complete(monkeypatch) -> None:
    states = [_state(1)]
    monkeypatch.setattr(
        coverage_service.article_repository,
        "count_articles",
        lambda _db: 1,
    )
    monkeypatch.setattr(coverage_service, "_has_consumptions", lambda _db: True)
    monkeypatch.setattr(coverage_service, "_forecastable_states", lambda _db: states)
    monkeypatch.setattr(
        coverage_service,
        "_valid_forecast_cache_by_article",
        lambda _db, _states: {1: [SimpleNamespace()]},
    )
    monkeypatch.setattr(
        coverage_service,
        "_coverage_versions",
        lambda _cache: {1: "v1"},
    )
    monkeypatch.setattr(
        coverage_service.risk_repository,
        "get_cached_risk_versions",
        lambda _db, _ids: {1: "v1"},
    )
    calls: list[int] = []
    monkeypatch.setattr(
        coverage_service.forecast_service,
        "forecast_article",
        lambda _db, article_id, **_kwargs: calls.append(article_id),
    )

    result = coverage_service.ensure_coverage_step(object())

    assert result.started is False
    assert calls == []
    assert result.status.complete is True
    assert result.status.risk_cache_ready is True
    assert result.status.risk_cache_status == "ready"


def test_coverage_reports_forecast_complete_but_risk_cache_empty(monkeypatch) -> None:
    states = [_state(1)]
    monkeypatch.setattr(
        coverage_service.article_repository,
        "count_articles",
        lambda _db: 1,
    )
    monkeypatch.setattr(coverage_service, "_has_consumptions", lambda _db: True)
    monkeypatch.setattr(coverage_service, "_forecastable_states", lambda _db: states)
    monkeypatch.setattr(
        coverage_service,
        "_valid_forecast_cache_by_article",
        lambda _db, _states: {1: [SimpleNamespace()]},
    )
    monkeypatch.setattr(
        coverage_service,
        "_coverage_versions",
        lambda _cache: {1: "v1"},
    )
    monkeypatch.setattr(
        coverage_service.risk_repository,
        "get_cached_risk_versions",
        lambda _db, _ids: {},
    )

    status = coverage_service.get_coverage_status(object())

    assert status.coverage_percent == 100
    assert status.complete is False
    assert status.risk_cache_ready is False
    assert status.risk_cache_count == 0
    assert status.risk_cache_status == "empty"


def test_coverage_reports_stale_risk_cache_version(monkeypatch) -> None:
    states = [_state(1)]
    monkeypatch.setattr(
        coverage_service.article_repository,
        "count_articles",
        lambda _db: 1,
    )
    monkeypatch.setattr(coverage_service, "_has_consumptions", lambda _db: True)
    monkeypatch.setattr(coverage_service, "_forecastable_states", lambda _db: states)
    monkeypatch.setattr(
        coverage_service,
        "_valid_forecast_cache_by_article",
        lambda _db, _states: {1: [SimpleNamespace()]},
    )
    monkeypatch.setattr(
        coverage_service,
        "_coverage_versions",
        lambda _cache: {1: "v1"},
    )
    monkeypatch.setattr(
        coverage_service.risk_repository,
        "get_cached_risk_versions",
        lambda _db, _ids: {1: "v0"},
    )

    status = coverage_service.get_coverage_status(object())

    assert status.coverage_percent == 100
    assert status.complete is False
    assert status.risk_cache_ready is False
    assert status.risk_cache_count == 1
    assert status.risk_cache_status == "stale"


def test_background_runner_is_requested_when_coverage_is_incomplete(monkeypatch) -> None:
    started: list[str] = []
    monkeypatch.setattr(
        coverage_service,
        "get_coverage_status",
        lambda _db: coverage_service.CoverageStatus(
            forecastable_articles=1,
            cached_articles=0,
            risk_cached_articles=0,
            coverage_percent=0,
            complete=False,
            running=False,
            has_articles=True,
            has_consumptions=True,
            message="pending",
        ),
    )

    class FakeThread:
        def __init__(self, *, target, kwargs, name, daemon) -> None:
            self.target = target
            self.kwargs = kwargs
            self.name = name
            self.daemon = daemon

        def start(self) -> None:
            started.append(self.name)
            coverage_service._runner_lock.release()

    monkeypatch.setattr(coverage_service, "Thread", FakeThread)

    requested = coverage_service.request_coverage_background_run(
        SimpleNamespace(get_bind=lambda: object())
    )

    assert requested is True
    assert started == ["pharmaflow-coverage-runner"]


def test_background_runner_is_not_requested_when_coverage_is_complete(
    monkeypatch,
) -> None:
    started: list[str] = []
    monkeypatch.setattr(
        coverage_service,
        "get_coverage_status",
        lambda _db: coverage_service.CoverageStatus(
            forecastable_articles=1,
            cached_articles=1,
            risk_cached_articles=1,
            coverage_percent=100,
            complete=True,
            running=False,
            has_articles=True,
            has_consumptions=True,
            message="complete",
        ),
    )
    monkeypatch.setattr(
        coverage_service,
        "Thread",
        lambda **_kwargs: SimpleNamespace(
            start=lambda: started.append("started")
        ),
    )

    requested = coverage_service.request_coverage_background_run(object())

    assert requested is False
    assert started == []


def test_background_runner_lock_prevents_double_launch(monkeypatch) -> None:
    monkeypatch.setattr(
        coverage_service,
        "get_coverage_status",
        lambda _db: coverage_service.CoverageStatus(
            forecastable_articles=1,
            cached_articles=0,
            risk_cached_articles=0,
            coverage_percent=0,
            complete=False,
            running=True,
            has_articles=True,
            has_consumptions=True,
            message="running",
        ),
    )
    acquired = coverage_service._runner_lock.acquire(blocking=False)
    assert acquired is True
    try:
        requested = coverage_service.request_coverage_background_run(object())
    finally:
        coverage_service._runner_lock.release()

    assert requested is False


def test_run_coverage_to_completion_advances_until_complete(monkeypatch) -> None:
    statuses = [
        coverage_service.CoverageStatus(
            forecastable_articles=2,
            cached_articles=0,
            risk_cached_articles=0,
            coverage_percent=0,
            complete=False,
            running=True,
            has_articles=True,
            has_consumptions=True,
            message="pending",
        ),
        coverage_service.CoverageStatus(
            forecastable_articles=2,
            cached_articles=1,
            risk_cached_articles=0,
            coverage_percent=50,
            complete=False,
            running=True,
            has_articles=True,
            has_consumptions=True,
            message="partial",
        ),
        coverage_service.CoverageStatus(
            forecastable_articles=2,
            cached_articles=2,
            risk_cached_articles=2,
            coverage_percent=100,
            complete=True,
            running=False,
            has_articles=True,
            has_consumptions=True,
            message="complete",
        ),
    ]
    status_iter = iter(statuses)
    steps: list[int] = []

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    monkeypatch.setattr(
        coverage_service,
        "get_coverage_status",
        lambda _db: next(status_iter),
    )
    monkeypatch.setattr(
        coverage_service,
        "ensure_coverage_step",
        lambda _db, **_kwargs: steps.append(1)
        or coverage_service.CoverageRunResult(
            status=next(status_iter),
            started=True,
            generated_articles=1,
            skipped_articles=0,
        ),
    )

    coverage_service.run_coverage_to_completion(
        max_steps=5,
        session_factory=lambda: FakeSession(),
    )

    assert steps == [1]


def test_coverage_generates_only_missing_articles(monkeypatch) -> None:
    states = [_state(1), _state(2)]
    generated: list[int] = []
    monkeypatch.setattr(
        coverage_service.article_repository,
        "count_articles",
        lambda _db: 2,
    )
    monkeypatch.setattr(coverage_service, "_has_consumptions", lambda _db: True)
    monkeypatch.setattr(coverage_service, "_forecastable_states", lambda _db: states)
    monkeypatch.setattr(
        coverage_service,
        "_valid_forecast_cache_by_article",
        lambda _db, _states: {1: [SimpleNamespace()]},
    )
    monkeypatch.setattr(
        coverage_service,
        "_coverage_versions",
        lambda _cache: {1: "v1"},
    )
    monkeypatch.setattr(
        coverage_service.risk_repository,
        "get_cached_risk_versions",
        lambda _db, _ids: {1: "v1"},
    )
    monkeypatch.setattr(
        coverage_service.forecast_service,
        "forecast_article",
        lambda _db, article_id, **_kwargs: generated.append(article_id)
        or SimpleNamespace(from_cache=False),
    )

    result = coverage_service.ensure_coverage_step(
        object(),
        max_articles=1,
        refresh_risk_cache_when_complete=False,
    )

    assert result.started is True
    assert result.generated_articles == 1
    assert generated == [2]


def test_coverage_lock_prevents_double_launch(monkeypatch) -> None:
    monkeypatch.setattr(
        coverage_service,
        "get_coverage_status",
        lambda _db: coverage_service.CoverageStatus(
            forecastable_articles=1,
            cached_articles=0,
            risk_cached_articles=0,
            coverage_percent=0,
            complete=False,
            running=True,
            has_articles=True,
            has_consumptions=True,
            message="running",
        ),
    )
    acquired = coverage_service._coverage_lock.acquire(blocking=False)
    assert acquired is True
    try:
        result = coverage_service.ensure_coverage_step(object())
    finally:
        coverage_service._coverage_lock.release()

    assert result.started is False
    assert result.generated_articles == 0
    assert result.status.running is True


def test_risk_cache_refresh_is_called_when_forecast_coverage_is_complete(
    monkeypatch,
) -> None:
    states = [_state(1)]
    refreshed: list[bool] = []
    monkeypatch.setattr(
        coverage_service.article_repository,
        "count_articles",
        lambda _db: 1,
    )
    monkeypatch.setattr(coverage_service, "_has_consumptions", lambda _db: True)
    monkeypatch.setattr(coverage_service, "_forecastable_states", lambda _db: states)
    monkeypatch.setattr(
        coverage_service,
        "_valid_forecast_cache_by_article",
        lambda _db, _states: {1: [SimpleNamespace()]},
    )
    monkeypatch.setattr(
        coverage_service,
        "_coverage_versions",
        lambda _cache: {1: "v1"},
    )
    monkeypatch.setattr(
        coverage_service.risk_repository,
        "get_cached_risk_versions",
        lambda _db, _ids: {},
    )

    from app.services import risk_service

    monkeypatch.setattr(
        risk_service,
        "refresh_missing_risk_cache",
        lambda _db: refreshed.append(True) or 1,
    )

    coverage_service.ensure_coverage_step(object())

    assert refreshed == [True]


def test_consumption_import_triggers_coverage_check_after_success(monkeypatch) -> None:
    db = SimpleNamespace(
        commits=0,
        rollbacks=0,
        commit=lambda: setattr(db, "commits", db.commits + 1),
        rollback=lambda: setattr(db, "rollbacks", db.rollbacks + 1),
    )
    summary = ImportAnalysisSummary(
        file_name="pytest.xlsx",
        import_class=ImportClass.consommations,
        status=ImportStatus.pending,
    )
    monkeypatch.setattr(
        import_service.article_repository,
        "count_articles",
        lambda _db: 1,
    )
    monkeypatch.setattr(
        import_service.import_validation_service,
        "validate_dataframe",
        lambda *_args, **_kwargs: SimpleNamespace(is_valid=True, summary=summary),
    )
    monkeypatch.setattr(
        import_service.import_cleaning_service,
        "clean_dataframe",
        lambda df, _class: SimpleNamespace(
            dataframe=df,
            rows_removed=0,
            removed_by_rule={},
        ),
    )
    monkeypatch.setattr(
        import_service.import_processing_service,
        "process_dataframe",
        lambda df, _class: SimpleNamespace(dataframe=df),
    )
    monkeypatch.setattr(
        import_service.import_aggregation_service,
        "aggregate_dataframe",
        lambda df, _class: SimpleNamespace(
            dataframe=df,
            negative_rows_ignored=0,
            rows_aggregated=0,
        ),
    )
    monkeypatch.setattr(
        import_service,
        "_filter_consumptions_by_existing_articles",
        lambda _db, _class, df: import_service.ArticleMatchingResult(
            dataframe=df,
            referenced_articles_count=1,
            recognized_articles_count=1,
        ),
    )
    monkeypatch.setattr(
        import_service.import_insertion_service,
        "insert_dataframe",
        lambda *_args: SimpleNamespace(
            rows_inserted_or_updated=1,
            rows_skipped=0,
            errors=[],
        ),
    )
    monkeypatch.setattr(
        import_service.article_classification_service,
        "recalculate_abc_classes",
        lambda _db: None,
    )
    monkeypatch.setattr(
        import_service.import_audit_service,
        "build_audit_payload_from_results",
        lambda **_kwargs: {},
    )
    monkeypatch.setattr(
        import_service.import_audit_service,
        "create_import_audit_log",
        lambda *_args, **_kwargs: SimpleNamespace(action="pytest_import"),
    )
    coverage_calls: list[bool] = []
    monkeypatch.setattr(
        import_service.coverage_service,
        "request_coverage_background_run",
        lambda _db: coverage_calls.append(True),
    )

    response = import_service.run_import_pipeline_from_dataframe(
        db,
        pd.DataFrame({"article": ["PYTEST"], "qte": [1]}),
        import_class=ImportClass.consommations,
        file_name="pytest.xlsx",
    )

    assert response.success is True
    assert coverage_calls == [True]
