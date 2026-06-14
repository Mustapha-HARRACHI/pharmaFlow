from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import Date, Integer, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Consommation(Base):
    """Daily consumption time-series table."""

    __tablename__ = "consommations"

    id_consommation: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    famille_code: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    article: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    qte: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    date_consommation: Mapped[date] = mapped_column(Date, nullable=False, index=True)
