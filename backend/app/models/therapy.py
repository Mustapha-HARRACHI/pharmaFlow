from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.atc_code import AtcCode


class Therapy(Base):
    """ATC level-2 therapeutic class reference table."""

    __tablename__ = "therapies"

    niveau_2: Mapped[str] = mapped_column(String(10), primary_key=True)
    classe: Mapped[str] = mapped_column(String(255), nullable=False)

    atc_codes: Mapped[list["AtcCode"]] = relationship(back_populates="therapy")