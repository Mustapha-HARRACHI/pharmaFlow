from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.risks import (
    RiskEvaluationResponse,
    RiskSortBy,
    RiskSortDirection,
)
from app.services import risk_service


router = APIRouter(prefix="/risks")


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
