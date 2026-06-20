from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.dashboard import DashboardOverviewResponse
from app.services import dashboard_service


router = APIRouter(prefix="/dashboard")


@router.get("/overview", response_model=DashboardOverviewResponse)
def get_dashboard_overview(
    db: Annotated[Session, Depends(get_db)],
) -> DashboardOverviewResponse:
    return dashboard_service.get_dashboard_overview(db)
