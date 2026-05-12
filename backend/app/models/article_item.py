from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class ArticleItem(Base):
    __tablename__ = "article_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    his_article_id: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    family_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    date_permp: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_1er_entree: Mapped[date | None] = mapped_column(Date, nullable=True)
    stock: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    pareto_classification: Mapped[str | None] = mapped_column(String(64), nullable=True)
    atc: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cold_chain: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    daily_consumptions: Mapped[list["DailyConsumption"]] = relationship(back_populates="item")
