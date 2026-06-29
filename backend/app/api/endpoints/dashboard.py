from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.dashboard import (
    DashboardCoverageGenerationResponse,
    DashboardDetailKind,
    DashboardDetailResponse,
    DashboardOverviewResponse,
)
from app.services import dashboard_service


router = APIRouter(prefix="/dashboard")


@router.get("/overview", response_model=DashboardOverviewResponse)
def get_dashboard_overview(
    db: Annotated[Session, Depends(get_db)],
) -> DashboardOverviewResponse:
    return dashboard_service.get_dashboard_overview(db)


@router.get("/details/{kind}", response_model=DashboardDetailResponse)
def get_dashboard_detail(
    kind: DashboardDetailKind,
    db: Annotated[Session, Depends(get_db)],
) -> DashboardDetailResponse:
    return dashboard_service.get_dashboard_detail(db, kind)


@router.post(
    "/coverage/generate-next",
    response_model=DashboardCoverageGenerationResponse,
)
def generate_next_dashboard_forecast_cache(
    db: Annotated[Session, Depends(get_db)],
) -> DashboardCoverageGenerationResponse:
    try:
        return dashboard_service.generate_next_forecast_cache(db)
    except dashboard_service.DashboardCoverageGenerationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
