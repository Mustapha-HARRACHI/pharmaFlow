from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import case, func, select, tuple_
from sqlalchemy.orm import Session

from app.models.article import Article
from app.models.atc_code import AtcCode
from app.models.commercial import Commercial
from app.models.consommation import Consommation
from app.models.depot import Depot
from app.models.therapy import Therapy


ArticleActiveFilter = str

FAMILY_LABELS = {
    900: "F-MEDICAMENTS",
    901: "F-FONGIBLES",
    902: "LAIT MEDICAL",
    903: "PAMP",
    904: "PRESTATION DE DESINFECTION",
    905: "OSTEOSYNTHESE ET PROTHESE",
    906: "R-RADIO-ACTIF PHARMACEUTIQUES",
    907: "GAZ MEDICAUX",
    908: "PRÉPARATION&MATIÈRE PREMIÈRE",
    909: "PREPARATOIRE DE LA PHARMACIE",
    910: "F-PRODUITS SANGUINS LABILES",
    920: "ARTICLES DU LABORATOIRE",
}


def get_family_label(famille_code: int) -> str:
    return FAMILY_LABELS.get(famille_code, f"Famille {famille_code}")


def _article_filters(
    *,
    search: str | None = None,
    famille_code: int | None = None,
    chaine_froid: bool | None = None,
    active_filter: ArticleActiveFilter = "all",
) -> list[object]:
    filters: list[object] = []
    if search and search.strip():
        filters.append(Article.nomenclature.ilike(f"%{search.strip()}%"))
    if famille_code is not None:
        filters.append(Article.famille_code == famille_code)
    if chaine_froid is not None:
        filters.append(Article.chaine_froid.is_(chaine_froid))
    if active_filter == "active":
        filters.append(Article.active.is_(True))
    elif active_filter == "inactive":
        filters.append(Article.active.is_(False))
    return filters


def count_articles(
    db: Session,
    *,
    search: str | None = None,
    famille_code: int | None = None,
    chaine_froid: bool | None = None,
    active_filter: ArticleActiveFilter = "all",
) -> int:
    statement = select(func.count()).select_from(Article).where(
        *_article_filters(
            search=search,
            famille_code=famille_code,
            chaine_froid=chaine_froid,
            active_filter=active_filter,
        )
    )
    return int(db.scalar(statement) or 0)


def list_articles_base(
    db: Session,
    *,
    search: str | None = None,
    famille_code: int | None = None,
    chaine_froid: bool | None = None,
    active_filter: ArticleActiveFilter = "all",
    page: int = 1,
    page_size: int = 20,
) -> list[Article]:
    safe_page = max(1, page)
    safe_page_size = max(1, page_size)
    statement = (
        select(Article)
        .where(
            *_article_filters(
                search=search,
                famille_code=famille_code,
                chaine_froid=chaine_froid,
                active_filter=active_filter,
            )
        )
        .order_by(Article.active.desc(), Article.nomenclature.asc())
        .offset((safe_page - 1) * safe_page_size)
        .limit(safe_page_size)
    )
    return list(db.scalars(statement))


def get_article_commercial_aggregates(
    db: Session,
    article_ids: list[int],
) -> dict[int, dict[str, object]]:
    if not article_ids:
        return {}

    stock_value = func.coalesce(
        func.sum(Commercial.stock * Commercial.prix),
        Decimal("0"),
    ).label("stock_value")
    statement = (
        select(
            Commercial.id_article,
            stock_value,
            func.avg(Commercial.prix).label("prix_moy"),
            func.max(Commercial.prix).label("prix_max"),
        )
        .where(
            Commercial.id_article.is_not(None),
            Commercial.id_article.in_(article_ids),
        )
        .group_by(Commercial.id_article)
    )

    return {
        int(row.id_article): {
            "stock_value": row.stock_value,
            "prix_moy": row.prix_moy,
            "prix_max": row.prix_max,
        }
        for row in db.execute(statement)
        if row.id_article is not None
    }


def get_article_stock_summaries(
    db: Session,
    article_ids: list[int],
) -> dict[int, dict[str, object]]:
    if not article_ids:
        return {}

    stock_value = func.coalesce(
        func.sum(Commercial.stock * Commercial.prix),
        Decimal("0"),
    ).label("stock_value")
    statement = (
        select(
            Commercial.id_article,
            func.coalesce(func.sum(Commercial.stock), 0).label("total_stock"),
            stock_value,
            func.avg(Commercial.prix).label("prix_moy"),
            func.max(Commercial.prix).label("prix_max"),
            func.count(Commercial.idarticulo).label("commercial_lines_count"),
        )
        .where(
            Commercial.id_article.is_not(None),
            Commercial.id_article.in_(article_ids),
        )
        .group_by(Commercial.id_article)
    )

    return {
        int(row.id_article): {
            "total_stock": int(row.total_stock or 0),
            "stock_value": row.stock_value,
            "prix_moy": row.prix_moy,
            "prix_max": row.prix_max,
            "commercial_lines_count": int(row.commercial_lines_count or 0),
        }
        for row in db.execute(statement)
        if row.id_article is not None
    }


def get_article_consumption_totals(
    db: Session,
    article_ids: list[int],
) -> dict[int, Decimal]:
    if not article_ids:
        return {}

    statement = (
        select(
            Article.id_article,
            func.coalesce(func.sum(Consommation.qte), Decimal("0")).label("total_consumed_qte"),
        )
        .join(
            Consommation,
            (Consommation.famille_code == Article.famille_code)
            & (Consommation.article == Article.nomenclature),
        )
        .where(Article.id_article.in_(article_ids))
        .group_by(Article.id_article)
    )

    return {
        int(row.id_article): row.total_consumed_qte
        for row in db.execute(statement)
    }


def list_consumptions_for_article_identity(
    db: Session,
    *,
    famille_code: int,
    nomenclature: str,
) -> list[Consommation]:
    statement = (
        select(Consommation)
        .where(
            Consommation.famille_code == famille_code,
            Consommation.article == nomenclature,
        )
        .order_by(Consommation.date_consommation.asc(), Consommation.id_consommation.asc())
    )
    return list(db.scalars(statement))


def get_existing_article_identities(
    db: Session,
    identities: set[tuple[int, str]],
) -> set[tuple[int, str]]:
    if not identities:
        return set()

    statement = select(Article.famille_code, Article.nomenclature).where(
        tuple_(Article.famille_code, Article.nomenclature).in_(list(identities))
    )
    return {
        (int(row.famille_code), row.nomenclature)
        for row in db.execute(statement)
    }


def get_article_stats(db: Session) -> dict[str, int]:
    statement = select(
        func.count(Article.id_article).label("total"),
        func.coalesce(func.sum(case((Article.active.is_(True), 1), else_=0)), 0).label("active_count"),
        func.coalesce(func.sum(case((Article.active.is_(False), 1), else_=0)), 0).label("inactive_count"),
        func.coalesce(func.sum(case((Article.chaine_froid.is_(True), 1), else_=0)), 0).label("cold_chain_count"),
        func.coalesce(func.sum(case((Article.chaine_froid.is_(False), 1), else_=0)), 0).label("non_cold_chain_count"),
    )
    row = db.execute(statement).one()
    return {
        "total": int(row.total or 0),
        "active_count": int(row.active_count or 0),
        "inactive_count": int(row.inactive_count or 0),
        "cold_chain_count": int(row.cold_chain_count or 0),
        "non_cold_chain_count": int(row.non_cold_chain_count or 0),
    }


def get_family_counts(db: Session) -> list[dict[str, object]]:
    statement = (
        select(Article.famille_code, func.count(Article.id_article).label("count"))
        .group_by(Article.famille_code)
        .order_by(Article.famille_code.asc())
    )
    return [
        {
            "famille_code": row.famille_code,
            "label": get_family_label(row.famille_code),
            "count": int(row.count),
        }
        for row in db.execute(statement)
    ]


def list_atc_codes(db: Session) -> list[AtcCode]:
    statement = select(AtcCode).where(func.trim(AtcCode.dci) != "")
    return list(db.scalars(statement))


def get_therapy_map(db: Session) -> dict[str, str]:
    statement = select(Therapy.niveau_2, Therapy.classe)
    return {row.niveau_2: row.classe for row in db.execute(statement)}


def get_article_by_id(db: Session, id_article: int) -> Article | None:
    return db.get(Article, id_article)


def get_commercial_by_id(db: Session, idarticulo: int) -> Commercial | None:
    return db.get(Commercial, idarticulo)


def list_commercials_for_article(db: Session, id_article: int) -> list[Commercial]:
    statement = (
        select(Commercial)
        .where(Commercial.id_article == id_article)
        .order_by(Commercial.articulo.asc(), Commercial.idarticulo.asc())
    )
    return list(db.scalars(statement))


def get_latest_commercial_expiry_date(
    db: Session,
    id_article: int,
) -> date | None:
    return db.scalar(
        select(func.max(Commercial.date_peremption)).where(
            Commercial.id_article == id_article,
        )
    )


def get_commercial_for_article(
    db: Session,
    *,
    id_article: int,
    idarticulo: int,
) -> Commercial | None:
    statement = select(Commercial).where(
        Commercial.id_article == id_article,
        Commercial.idarticulo == idarticulo,
    )
    return db.scalar(statement)


def list_depots(db: Session) -> list[Depot]:
    return list(db.scalars(select(Depot).order_by(Depot.code_depot.asc())))


def get_depot_by_code(db: Session, code_depot: int) -> Depot | None:
    return db.get(Depot, code_depot)


def create_article(
    db: Session,
    *,
    dci: str,
    nomenclature: str,
    famille_code: int,
    chaine_froid: bool,
    description: str | None = None,
    image_path: str | None = None,
) -> Article:
    article = Article(
        dci=dci,
        nomenclature=nomenclature,
        famille_code=famille_code,
        description=description,
        image_path=image_path,
        chaine_froid=chaine_froid,
        active=True,
    )
    db.add(article)
    db.flush()
    return article


def create_commercial(
    db: Session,
    *,
    idarticulo: int,
    articulo: str,
    stock: int,
    prix: Decimal,
    code_depot: int,
    id_article: int,
    lot: str | None = None,
    date_peremption: object | None = None,
) -> Commercial:
    commercial = Commercial(
        idarticulo=idarticulo,
        articulo=articulo,
        stock=stock,
        prix=prix,
        lot=lot,
        date_peremption=date_peremption,
        code_depot=code_depot,
        id_article=id_article,
    )
    db.add(commercial)
    db.flush()
    return commercial


def update_article_fields(
    db: Session,
    *,
    id_article: int,
    dci: str | None = None,
    nomenclature: str | None = None,
    famille_code: int | None = None,
    description: str | None = None,
    image_path: str | None = None,
    chaine_froid: bool | None = None,
    active: bool | None = None,
    set_description: bool = False,
    set_image_path: bool = False,
) -> Article | None:
    article = get_article_by_id(db, id_article)
    if article is None:
        return None

    if dci is not None:
        article.dci = dci
    if nomenclature is not None:
        article.nomenclature = nomenclature
    if famille_code is not None:
        article.famille_code = famille_code
    if set_description:
        article.description = description
    if set_image_path:
        article.image_path = image_path
    if chaine_froid is not None:
        article.chaine_froid = chaine_froid
    if active is not None:
        article.active = active

    db.flush()
    return article


def update_commercial(
    db: Session,
    commercial: Commercial,
    *,
    articulo: str | None = None,
    stock: int | None = None,
    prix: Decimal | None = None,
    code_depot: int | None = None,
    lot: str | None = None,
    date_peremption: object | None = None,
    set_lot: bool = False,
    set_date_peremption: bool = False,
) -> Commercial:
    if articulo is not None:
        commercial.articulo = articulo
    if stock is not None:
        commercial.stock = stock
    if prix is not None:
        commercial.prix = prix
    if code_depot is not None:
        commercial.code_depot = code_depot
    if set_lot:
        commercial.lot = lot
    if set_date_peremption:
        commercial.date_peremption = date_peremption

    db.flush()
    return commercial


def update_article_flags(
    db: Session,
    *,
    id_article: int,
    chaine_froid: bool | None = None,
    active: bool | None = None,
) -> Article | None:
    return update_article_fields(
        db,
        id_article=id_article,
        chaine_froid=chaine_froid,
        active=active,
    )
