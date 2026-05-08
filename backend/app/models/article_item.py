from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class ArticleItem(Base):
    __tablename__ = "article_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    his_article_id: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    dci_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    dci_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    family_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    group_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    subgroup_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    daily_consumptions: Mapped[list["DailyConsumption"]] = relationship(back_populates="item")
