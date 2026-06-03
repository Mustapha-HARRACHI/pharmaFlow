from __future__ import annotations

from datetime import date

from sqlalchemy import Date, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Consommation(Base):
    """Daily consumption time-series table."""

    __tablename__ = "consommations"

    article: Mapped[str] = mapped_column(Text, primary_key=True)
    date_consommation: Mapped[date] = mapped_column(Date, primary_key=True, index=True)
    qte: Mapped[int] = mapped_column(Integer, nullable=False)