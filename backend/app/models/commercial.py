from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.article import Article
    from app.models.depot import Depot


class Commercial(Base):
    """Commercial/HIS article state."""

    __tablename__ = "commercials"

    idarticulo: Mapped[int] = mapped_column(Integer, primary_key=True)

    articulo: Mapped[str] = mapped_column(Text, nullable=False, index=True)

    stock: Mapped[int] = mapped_column(Integer, nullable=False)

    prix: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)

    lot: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)

    date_peremption: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)

    code_depot: Mapped[int] = mapped_column(
        ForeignKey("depots.code_depot", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    id_article: Mapped[int | None] = mapped_column(
        ForeignKey("articles.id_article", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    article: Mapped["Article | None"] = relationship(back_populates="commercials")
    depot: Mapped["Depot"] = relationship(back_populates="commercials")