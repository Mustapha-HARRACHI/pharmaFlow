from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.article import Article


class Depot(Base):
    __tablename__ = "depots"

    code: Mapped[int] = mapped_column(Integer, primary_key=True)
    depot: Mapped[str] = mapped_column(String(255), nullable=False)

    articles: Mapped[list["Article"]] = relationship(
        "Article",
        back_populates="depot_ref",
    )