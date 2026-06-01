from __future__ import annotations

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AtcCode(Base):
    __tablename__ = "atc_codes"

    id_atc: Mapped[int] = mapped_column(Integer, primary_key=True)
    dci: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    atc: Mapped[str | None] = mapped_column(String(50), nullable=True)
    niveau_2: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)