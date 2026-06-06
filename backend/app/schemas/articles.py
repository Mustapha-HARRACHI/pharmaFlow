from __future__ import annotations

from datetime import date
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


class ArticleOptionFamily(BaseModel):
    famille_code: int
    label: str


class ArticleDepotOption(BaseModel):
    code_depot: int
    depot: str


class ArticleListResponse(BaseModel):
    items: list[ArticleListItem]
    total: int
    page: int
    page_size: int
    pages: int
    stats: ArticleListStats
    families: list[ArticleFamilyOption]


class ArticlePatch(BaseModel):
    dci: str | None = None
    nomenclature: str | None = None
    famille_code: int | None = None
    chaine_froid: bool | None = None
    active: bool | None = None


class ArticleCreateData(BaseModel):
    dci: str | None = None
    nomenclature: str
    famille_code: int
    chaine_froid: bool = False


class CommercialCreate(BaseModel):
    idarticulo: int
    articulo: str
    stock: int
    prix: Decimal | float
    code_depot: int
    lot: str | None = None
    date_peremption: date | None = None


class CommercialPatch(BaseModel):
    articulo: str | None = None
    stock: int | None = None
    prix: Decimal | float | None = None
    code_depot: int | None = None
    lot: str | None = None
    date_peremption: date | None = None


class ArticleCreateRequest(BaseModel):
    article: ArticleCreateData
    commercials: list[CommercialCreate]


class CommercialLineResponse(BaseModel):
    idarticulo: int
    articulo: str
    stock: int
    prix: Decimal | float
    lot: str | None = None
    date_peremption: date | None = None
    code_depot: int
    depot_label: str | None = None

    model_config = ConfigDict(from_attributes=True)


class ArticleDetailResponse(BaseModel):
    id_article: int
    dci: str
    nomenclature: str
    famille_code: int
    famille_label: str
    chaine_froid: bool
    active: bool
    commercials: list[CommercialLineResponse]

    model_config = ConfigDict(from_attributes=True)


class ArticleOptionsResponse(BaseModel):
    families: list[ArticleOptionFamily]
    depots: list[ArticleDepotOption]
