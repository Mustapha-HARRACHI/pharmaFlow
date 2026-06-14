from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.article import Article
from app.models.audit_log import AuditLog
from app.models.commercial import Commercial
from app.models.consommation import Consommation


def get_article_by_identity(
    db: Session,
    *,
    dci: str,
    nomenclature: str,
    famille_code: int,
) -> Article | None:
    return db.scalar(
        select(Article).where(
            Article.dci == dci,
            Article.nomenclature == nomenclature,
            Article.famille_code == famille_code,
        )
    )


def get_or_create_article(
    db: Session,
    *,
    dci: str,
    nomenclature: str,
    famille_code: int,
) -> Article:
    article = get_article_by_identity(
        db,
        dci=dci,
        nomenclature=nomenclature,
        famille_code=famille_code,
    )
    if article is not None:
        return article

    article = Article(
        dci=dci,
        nomenclature=nomenclature,
        famille_code=famille_code,
    )
    db.add(article)
    db.flush()
    return article


def upsert_commercial(
    db: Session,
    *,
    idarticulo: int,
    articulo: str,
    stock: int,
    prix: Decimal | int | float | str,
    lot: str | None,
    date_peremption: date | None,
    code_depot: int,
    id_article: int | None,
) -> Commercial:
    commercial = db.get(Commercial, idarticulo)
    if commercial is None:
        commercial = Commercial(idarticulo=idarticulo)
        db.add(commercial)

    commercial.articulo = articulo
    commercial.stock = stock
    commercial.prix = prix
    commercial.lot = lot
    commercial.date_peremption = date_peremption
    commercial.code_depot = code_depot
    commercial.id_article = id_article
    db.flush()
    return commercial


def upsert_consommation(
    db: Session,
    *,
    famille_code: int,
    article: str,
    date_consommation: date,
    qte: Decimal | int | float | str,
) -> Consommation:
    cleaned_article = article.strip()
    if famille_code is None:
        raise ValueError("famille_code must not be None")
    if not cleaned_article:
        raise ValueError("article must not be empty")
    if date_consommation is None:
        raise ValueError("date_consommation must not be None")

    consommation = db.scalar(
        select(Consommation).where(
            Consommation.famille_code == famille_code,
            Consommation.article == cleaned_article,
            Consommation.date_consommation == date_consommation,
        )
    )
    if consommation is None:
        consommation = Consommation(
            famille_code=famille_code,
            article=cleaned_article,
            date_consommation=date_consommation,
        )
        db.add(consommation)

    consommation.qte = qte
    db.flush()
    return consommation


def create_audit_log(
    db: Session,
    *,
    id_user: int | None,
    action: str,
) -> AuditLog:
    audit_log = AuditLog(
        id_user=id_user,
        action=action,
    )
    db.add(audit_log)
    db.flush()
    return audit_log
