from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.commercial import Commercial


class Depot(Base):
    """Hospital pharmacy depot / storage location reference table."""

    __tablename__ = "depots"

    code_depot: Mapped[int] = mapped_column(Integer, primary_key=True)
    depot: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)

    commercials: Mapped[list["Commercial"]] = relationship(back_populates="depot")