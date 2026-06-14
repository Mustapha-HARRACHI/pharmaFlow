from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Article, Consommation
from app.schemas.data_availability import DataAvailabilityResponse

router = APIRouter(prefix="/data-availability")


@router.get("", response_model=DataAvailabilityResponse)
def get_data_availability(
    db: Annotated[Session, Depends(get_db)],
) -> DataAvailabilityResponse:
    articles_count = db.scalar(select(func.count(Article.id_article))) or 0
    consommations_count = db.scalar(select(func.count(Consommation.id_consommation))) or 0

    return DataAvailabilityResponse(
        articles_count=articles_count,
        consommations_count=consommations_count,
        has_articles=articles_count > 0,
        has_consommations=consommations_count > 0,
    )
