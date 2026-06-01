from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.depot import Depot


class Article(Base):
    __tablename__ = "articles"

    id_article: Mapped[int] = mapped_column(Integer, primary_key=True)

    dci: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    nom_article: Mapped[str] = mapped_column(String(500), nullable=False)

    famille_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    chaine_froid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    abc_class: Mapped[str | None] = mapped_column(String(1), nullable=True)

    stock: Mapped[int | None] = mapped_column(Integer, nullable=True)
    point_cmd: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stock_securite: Mapped[int | None] = mapped_column(Integer, nullable=True)

    depot_code: Mapped[int | None] = mapped_column(
        ForeignKey("depots.code", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    prix_moy: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    prix_max: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)

    date_peremption: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_entree: Mapped[date | None] = mapped_column(Date, nullable=True)

    image_path: Mapped[str | None] = mapped_column(String(500), nullable=True)

    depot_ref: Mapped["Depot | None"] = relationship(
        "Depot",
        back_populates="articles",
    )