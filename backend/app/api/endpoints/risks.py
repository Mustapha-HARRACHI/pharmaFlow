from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.risks import (
    RiskCoverageStatusResponse,
    RiskEvaluationResponse,
    RiskSortBy,
    RiskSortDirection,
)
from app.services import coverage_service, risk_service


router = APIRouter(prefix="/risks")


@router.get("/coverage-status", response_model=RiskCoverageStatusResponse)
def get_risk_coverage_status(
    db: Annotated[Session, Depends(get_db)],
    retry: Annotated[bool, Query()] = False,
) -> RiskCoverageStatusResponse:
    coverage = coverage_service.get_coverage_status(db)
    if not risk_service.is_forecast_coverage_complete(coverage):
        coverage_service.request_coverage_background_run(db)
        coverage = coverage_service.get_coverage_status(db)
    elif (
        not coverage.risk_cache_ready
        and (retry or coverage.risk_cache_error is None)
    ):
        risk_service.ensure_risk_cache(db, run_in_background=True)
        coverage = coverage_service.get_coverage_status(db)
    status = (
        "complete"
        if coverage.complete
        else "partial"
        if coverage.cached_articles > 0 or coverage.risk_cached_articles > 0
        else "none"
    )
    return RiskCoverageStatusResponse(
        coverage_status=status,
        coverage_percent=coverage.coverage_percent,
        forecastable_articles=coverage.forecastable_articles,
        cached_articles=coverage.cached_articles,
        risk_cached_articles=coverage.risk_cached_articles,
        risk_cache_ready=coverage.risk_cache_ready,
        risk_cache_count=coverage.risk_cache_count,
        risk_cache_status=coverage.risk_cache_status,
        risk_cache_error=coverage.risk_cache_error,
        results_ready=coverage.complete,
        running=coverage.running,
        has_articles=coverage.has_articles,
        has_consumptions=coverage.has_consumptions,
        message=coverage.message,
    )


@router.post("/evaluate", response_model=RiskEvaluationResponse)
def evaluate_risks(
    db: Annotated[Session, Depends(get_db)],
    page: Annotated[int, Query()] = 1,
    page_size: Annotated[int, Query()] = 10,
    search: Annotated[str | None, Query()] = None,
    sort_by: Annotated[RiskSortBy | None, Query()] = None,
    sort_dir: Annotated[RiskSortDirection, Query()] = "asc",
) -> RiskEvaluationResponse:
    try:
        return risk_service.evaluate_risks(
            db,
            page=page,
            page_size=page_size,
            search=search,
            sort_by=sort_by,
            sort_dir=sort_dir,
        )
    except risk_service.RiskPaginationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
