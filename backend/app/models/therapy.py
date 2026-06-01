from __future__ import annotations

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Therapy(Base):
    __tablename__ = "therapies"

    niveau_2: Mapped[str] = mapped_column(String(50), primary_key=True)
    classe: Mapped[str] = mapped_column(String(255), nullable=False)