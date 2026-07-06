from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user, require_permission
from app.core.database import get_db
from app.core.roles import can_manage_articles
from app.models.user import User
from app.schemas.articles import (
    ArticleCreateRequest,
    ArticleDetailResponse,
    ArticleListItem,
    ArticleListResponse,
    ArticleOptionsResponse,
    ArticlePatch,
    ArticleViewResponse,
    CommercialCreate,
    CommercialLineResponse,
    CommercialPatch,
)
from app.schemas.forecasts import ArticleForecastResponse, ForecastHorizonMode
from app.services import article_service, audit_service, forecast_service


router = APIRouter(prefix="/articles")
ArticleManager = Annotated[User, Depends(require_permission(can_manage_articles))]
ALLOWED_SORT_BY = {"abc", "famille_code", "prix_moy", "prix_max"}
ALLOWED_SORT_ORDER = {"asc", "desc"}
ALLOWED_ACTIVE_FILTER = {"all", "active", "inactive"}


@router.get("", response_model=ArticleListResponse)
def list_articles(
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[str | None, Query()] = None,
    atc: Annotated[str | None, Query()] = None,
    classe: Annotated[str | None, Query()] = None,
    famille_code: Annotated[int | None, Query()] = None,
    chaine_froid: Annotated[bool | None, Query()] = None,
    page: Annotated[int, Query()] = 1,
    page_size: Annotated[int, Query()] = 20,
    sort_by: Annotated[str | None, Query()] = None,
    sort_order: Annotated[str, Query()] = "asc",
    active_filter: Annotated[str, Query()] = "all",
) -> ArticleListResponse:
    if sort_by is not None and sort_by not in ALLOWED_SORT_BY:
        raise HTTPException(status_code=400, detail="Tri invalide.")
    if sort_order not in ALLOWED_SORT_ORDER:
        raise HTTPException(status_code=400, detail="Ordre de tri invalide.")
    if active_filter not in ALLOWED_ACTIVE_FILTER:
        raise HTTPException(status_code=400, detail="Filtre actif invalide.")

    return article_service.build_article_list_response(
        db,
        search=search,
        atc=atc,
        classe=classe,
        famille_code=famille_code,
        chaine_froid=chaine_froid,
        page=page,
        page_size=page_size,
        sort_by=sort_by,  # type: ignore[arg-type]
        sort_order=sort_order,  # type: ignore[arg-type]
        active_filter=active_filter,  # type: ignore[arg-type]
    )


@router.post("", response_model=ArticleDetailResponse)
def create_article(
    request: ArticleCreateRequest,
    current_user: ArticleManager,
    db: Annotated[Session, Depends(get_db)],
) -> ArticleDetailResponse:
    try:
        article = article_service.create_article_with_commercials(db, request)
    except article_service.ArticleValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    audit_service.log_user_action(
        db,
        user=current_user,
        action=f'ARTICLE_CREATE id_article={article.id_article} nomenclature="{article.nomenclature}"',
        commit=True,
    )
    return article


@router.get("/options", response_model=ArticleOptionsResponse)
def get_article_options(
    db: Annotated[Session, Depends(get_db)],
) -> ArticleOptionsResponse:
    return article_service.build_article_options_response(db)


@router.get("/{id_article}/view", response_model=ArticleViewResponse)
def get_article_view(
    id_article: int,
    db: Annotated[Session, Depends(get_db)],
) -> ArticleViewResponse:
    article = article_service.get_article_view(db, id_article)
    if article is None:
        raise HTTPException(status_code=404, detail="Article introuvable.")
    return article


@router.post("/{id_article}/forecast", response_model=ArticleForecastResponse)
def create_article_forecast(
    id_article: int,
    db: Annotated[Session, Depends(get_db)],
    horizon_mode: Annotated[ForecastHorizonMode, Query()] = "next_year",
) -> ArticleForecastResponse:
    try:
        return forecast_service.forecast_article(
            db,
            id_article,
            horizon_mode=horizon_mode,
        )
    except forecast_service.ForecastArticleNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except forecast_service.ForecastEligibilityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{id_article}", response_model=ArticleDetailResponse)
def get_article_detail(
    id_article: int,
    db: Annotated[Session, Depends(get_db)],
) -> ArticleDetailResponse:
    article = article_service.get_article_detail(db, id_article)
    if article is None:
        raise HTTPException(status_code=404, detail="Article introuvable.")
    return article


@router.patch("/{id_article}", response_model=ArticleListItem)
def patch_article(
    id_article: int,
    patch: ArticlePatch,
    current_user: ArticleManager,
    db: Annotated[Session, Depends(get_db)],
) -> ArticleListItem:
    patch_data = patch.model_dump(exclude_unset=True)
    try:
        article = article_service.patch_article_flags(
            db,
            id_article=id_article,
            patch=patch,
        )
    except article_service.ArticleValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if article is None:
        raise HTTPException(status_code=404, detail="Article introuvable.")

    audit_service.log_user_action(
        db,
        user=current_user,
        action=_build_article_patch_audit_action(id_article, patch_data),
        commit=True,
    )
    return article


@router.post("/{id_article}/image", response_model=ArticleDetailResponse)
async def upload_article_image(
    id_article: int,
    image: Annotated[UploadFile, File()],
    current_user: ArticleManager,
    db: Annotated[Session, Depends(get_db)],
) -> ArticleDetailResponse:
    try:
        article = article_service.upload_article_image(
            db,
            id_article=id_article,
            file_bytes=await image.read(),
            original_filename=image.filename,
        )
    except article_service.ArticleImageUploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if article is None:
        raise HTTPException(status_code=404, detail="Article introuvable.")

    audit_service.log_user_action(
        db,
        user=current_user,
        action=f'ARTICLE_UPDATE id_article={id_article} fields="image_path"',
        commit=True,
    )
    return article


@router.delete("/{id_article}/image", response_model=ArticleDetailResponse)
def delete_article_image(
    id_article: int,
    current_user: ArticleManager,
    db: Annotated[Session, Depends(get_db)],
) -> ArticleDetailResponse:
    article = article_service.delete_article_image(db, id_article)
    if article is None:
        raise HTTPException(status_code=404, detail="Article introuvable.")

    audit_service.log_user_action(
        db,
        user=current_user,
        action=f'ARTICLE_UPDATE id_article={id_article} fields="image_path"',
        commit=True,
    )
    return article


@router.get("/{id_article}/commercials", response_model=list[CommercialLineResponse])
def list_article_commercials(
    id_article: int,
    db: Annotated[Session, Depends(get_db)],
) -> list[CommercialLineResponse]:
    commercials = article_service.list_commercials_for_article(db, id_article)
    if commercials is None:
        raise HTTPException(status_code=404, detail="Article introuvable.")
    return commercials


@router.post("/{id_article}/commercials", response_model=CommercialLineResponse)
def create_article_commercial(
    id_article: int,
    commercial: CommercialCreate,
    _current_user: ArticleManager,
    db: Annotated[Session, Depends(get_db)],
) -> CommercialLineResponse:
    try:
        row = article_service.create_commercial_for_article(
            db,
            id_article=id_article,
            commercial=commercial,
        )
    except article_service.ArticleValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if row is None:
        raise HTTPException(status_code=404, detail="Article introuvable.")
    return row


@router.patch("/{id_article}/commercials/{idarticulo}", response_model=CommercialLineResponse)
def patch_article_commercial(
    id_article: int,
    idarticulo: int,
    patch: CommercialPatch,
    _current_user: ArticleManager,
    db: Annotated[Session, Depends(get_db)],
) -> CommercialLineResponse:
    try:
        row = article_service.update_commercial_for_article(
            db,
            id_article=id_article,
            idarticulo=idarticulo,
            patch=patch,
        )
    except article_service.ArticleValidationError as exc:
        if str(exc) == "Article introuvable.":
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if row is None:
        raise HTTPException(status_code=404, detail="Ligne commerciale introuvable.")
    return row


def _build_article_patch_audit_action(id_article: int, patch_data: dict[str, object]) -> str:
    fields = ",".join(sorted(patch_data)) or "none"
    if patch_data.get("active") is False:
        return f'ARTICLE_DEACTIVATE id_article={id_article} fields="{fields}"'
    return f'ARTICLE_UPDATE id_article={id_article} fields="{fields}"'
