from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.articles import (
    ArticleConsumptionDashboard,
    ArticleCreate,
    ArticleListPage,
    ArticleRead,
    ArticleUpdate,
    FamilyCodeOption,
)
from app.services import article_service

router = APIRouter(prefix="/articles")


@router.get("", response_model=ArticleListPage)
def list_articles(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    search: str | None = Query(default=None),
    family_code: int | None = Query(default=None),
    include_inactive: bool = Query(default=False),
    sort_by: str = Query(default="updated_at"),
    sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
) -> ArticleListPage:
    return article_service.list_articles(
        db,
        page=page,
        page_size=page_size,
        search=search,
        family_code=family_code,
        include_inactive=include_inactive,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )


@router.get("/families", response_model=list[FamilyCodeOption])
def list_family_codes(
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[FamilyCodeOption]:
    return article_service.list_family_codes(db, include_inactive=include_inactive)


@router.get("/{article_id}", response_model=ArticleRead)
def get_article(article_id: int, db: Session = Depends(get_db)) -> ArticleRead:
    row = article_service.get_article_or_404(db, article_id)
    return ArticleRead.model_validate(row)


@router.get("/{article_id}/consumption-dashboard", response_model=ArticleConsumptionDashboard)
def get_article_consumption_dashboard(
    article_id: int,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    period: str = Query(default="daily"),
    db: Session = Depends(get_db),
) -> ArticleConsumptionDashboard:
    return article_service.get_article_consumption_dashboard(
        db,
        article_id=article_id,
        start_date=start_date,
        end_date=end_date,
        period=period,
    )


@router.post("", response_model=ArticleRead, status_code=201)
def create_article(payload: ArticleCreate, db: Session = Depends(get_db)) -> ArticleRead:
    return article_service.create_article(db, payload)


@router.put("/{article_id}", response_model=ArticleRead)
def update_article(article_id: int, payload: ArticleUpdate, db: Session = Depends(get_db)) -> ArticleRead:
    return article_service.update_article(db, article_id, payload)


@router.delete("/{article_id}")
def soft_delete_article(article_id: int, db: Session = Depends(get_db)) -> dict[str, str]:
    article_service.soft_delete_article(db, article_id)
    return {"status": "ok"}
