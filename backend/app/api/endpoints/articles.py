from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.articles import ArticleListItem, ArticleListResponse, ArticlePatch
from app.services import article_service


router = APIRouter(prefix="/articles")


@router.get("", response_model=ArticleListResponse)
def list_articles(
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[str | None, Query()] = None,
    famille_code: Annotated[int | None, Query()] = None,
    page: Annotated[int, Query()] = 1,
    page_size: Annotated[int, Query()] = 20,
) -> ArticleListResponse:
    return article_service.build_article_list_response(
        db,
        search=search,
        famille_code=famille_code,
        page=page,
        page_size=page_size,
    )


@router.patch("/{id_article}", response_model=ArticleListItem)
def patch_article(
    id_article: int,
    patch: ArticlePatch,
    db: Annotated[Session, Depends(get_db)],
) -> ArticleListItem:
    article = article_service.patch_article_flags(
        db,
        id_article=id_article,
        patch=patch,
    )
    if article is None:
        raise HTTPException(status_code=404, detail="Article introuvable.")

    return article
