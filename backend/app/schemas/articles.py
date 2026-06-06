from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict


ArticleSortBy = Literal["abc", "prix_moy", "prix_max"]
ArticleSortOrder = Literal["asc", "desc"]
ArticleActiveFilter = Literal["all", "active", "inactive"]


class ArticleListItem(BaseModel):
    id_article: int
    dci: str
    nomenclature: str
    famille_code: int
    famille_label: str
    atc: str | None = None
    niveau_2: str | None = None
    classe: str | None = None
    abc_class: str | None = None
    stock_value: Decimal | float = 0
    prix_moy: Decimal | float | None = None
    prix_max: Decimal | float | None = None
    chaine_froid: bool
    active: bool

    model_config = ConfigDict(from_attributes=True)


class ArticleListStats(BaseModel):
    total: int
    active_count: int
    inactive_count: int
    cold_chain_count: int
    non_cold_chain_count: int


class ArticleFamilyOption(BaseModel):
    famille_code: int
    label: str
    count: int


class ArticleListResponse(BaseModel):
    items: list[ArticleListItem]
    total: int
    page: int
    page_size: int
    pages: int
    stats: ArticleListStats
    families: list[ArticleFamilyOption]


class ArticlePatch(BaseModel):
    chaine_froid: bool | None = None
    active: bool | None = None
