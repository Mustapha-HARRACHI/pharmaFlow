from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models import ArticleItem
from app.repositories import article_repository
from app.schemas.articles import (
    ArticleCreate,
    ArticleListPage,
    ArticleRead,
    ArticleUpdate,
    FamilyCodeOption,
)


def _normalize_his_id(value: str) -> str:
    return value.strip()


def _normalize_name(value: str) -> str:
    return value.strip()


def _normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _normalize_pareto(value: str | None) -> str | None:
    text = _normalize_optional_text(value)
    if text is None:
        return None
    upper = text.upper()
    if upper not in {"A", "B", "C"}:
        raise AppException("Pareto classification must be one of: A, B, C.", status_code=400)
    return upper


def list_articles(
    db: Session,
    *,
    page: int,
    page_size: int,
    search: str | None,
    family_code: int | None,
    include_inactive: bool,
    sort_by: str,
    sort_dir: str,
) -> ArticleListPage:
    normalized_search = _normalize_optional_text(search)
    rows, total = article_repository.list_articles(
        db,
        page=page,
        page_size=page_size,
        search=normalized_search,
        family_code=family_code,
        include_inactive=include_inactive,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    return ArticleListPage(
        items=[ArticleRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def list_family_codes(db: Session, *, include_inactive: bool) -> list[FamilyCodeOption]:
    rows = article_repository.list_family_codes(db, include_inactive=include_inactive)
    return [FamilyCodeOption(value=value, count=count) for value, count in rows]


def get_article_or_404(db: Session, article_id: int) -> ArticleItem:
    row = article_repository.get_by_id(db, article_id)
    if row is None:
        raise AppException(f"Article {article_id} not found.", status_code=404)
    return row


def create_article(db: Session, payload: ArticleCreate) -> ArticleRead:
    his_article_id = _normalize_his_id(payload.his_article_id)
    name = _normalize_name(payload.name)
    if not his_article_id:
        raise AppException("HIS article ID is required.", status_code=400)
    if not name:
        raise AppException("Article name is required.", status_code=400)

    existing = article_repository.get_by_his_article_id(db, his_article_id)
    if existing is not None:
        raise AppException(f"Article with HIS ID '{his_article_id}' already exists.", status_code=409)

    row = ArticleItem(
        his_article_id=his_article_id,
        name=name,
        family_code=payload.family_code,
        lot=_normalize_optional_text(payload.lot),
        date_permp=payload.date_permp,
        date_1er_entree=payload.date_1er_entree,
        stock=payload.stock,
        pareto_classification=_normalize_pareto(payload.pareto_classification),
        atc=_normalize_optional_text(payload.atc),
        cold_chain=payload.cold_chain,
        is_active=True,
    )
    article_repository.create(db, row)
    db.commit()
    db.refresh(row)
    return ArticleRead.model_validate(row)


def update_article(db: Session, article_id: int, payload: ArticleUpdate) -> ArticleRead:
    row = get_article_or_404(db, article_id)

    his_article_id = _normalize_his_id(payload.his_article_id)
    name = _normalize_name(payload.name)
    if not his_article_id:
        raise AppException("HIS article ID is required.", status_code=400)
    if not name:
        raise AppException("Article name is required.", status_code=400)

    existing = article_repository.get_by_his_article_id(db, his_article_id)
    if existing is not None and existing.id != row.id:
        raise AppException(f"Article with HIS ID '{his_article_id}' already exists.", status_code=409)

    row.his_article_id = his_article_id
    row.name = name
    row.family_code = payload.family_code
    row.lot = _normalize_optional_text(payload.lot)
    row.date_permp = payload.date_permp
    row.date_1er_entree = payload.date_1er_entree
    row.stock = payload.stock
    row.pareto_classification = _normalize_pareto(payload.pareto_classification)
    row.atc = _normalize_optional_text(payload.atc)
    row.cold_chain = payload.cold_chain
    if payload.is_active is not None:
        row.is_active = payload.is_active

    db.commit()
    db.refresh(row)
    return ArticleRead.model_validate(row)


def soft_delete_article(db: Session, article_id: int) -> None:
    row = get_article_or_404(db, article_id)
    row.is_active = False
    db.commit()
