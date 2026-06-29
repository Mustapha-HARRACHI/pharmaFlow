from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.atc_code import AtcCode
    from app.models.commercial import Commercial


class Article(Base):
    """Normalized DCI / article master table.

    One row represents the normalized product identity used by pharmaFlow.
    Several commercial rows may point to the same normalized article.
    """

    __tablename__ = "articles"

    id_article: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dci: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    nomenclature: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    famille_code: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    image_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    chaine_froid: Mapped[bool] = mapped_column(Boolean, server_default="false")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true", index=True)

    commercials: Mapped[list["Commercial"]] = relationship(back_populates="article")

    # Logical/reference relationship, not a database FK, because atc_codes.dci is not unique.
    # Used for: articles.dci -> atc_codes.dci -> atc_codes.niveau_2 -> therapies.niveau_2.
    atc_codes: Mapped[list["AtcCode"]] = relationship(
        "AtcCode",
        primaryjoin="Article.dci == foreign(AtcCode.dci)",
        viewonly=True,
    )
