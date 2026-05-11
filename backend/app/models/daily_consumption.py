from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class DailyConsumption(Base):
    __tablename__ = "daily_consumptions"
    __table_args__ = (
        UniqueConstraint(
            "import_batch_id",
            "consumption_date",
            "item_id",
            "service_id",
            name="uq_daily_consumptions_by_batch_day_item_service",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    import_batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="SET NULL"), nullable=True, index=True
    )
    consumption_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("article_items.id", ondelete="RESTRICT"), nullable=False)
    idarticulo: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    service_id: Mapped[int | None] = mapped_column(
        ForeignKey("services.id", ondelete="SET NULL"), nullable=True
    )
    total_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, server_default="0")
    total_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    import_batch: Mapped["ImportBatch | None"] = relationship(back_populates="daily_consumptions")
    item: Mapped["ArticleItem"] = relationship(back_populates="daily_consumptions")
    service: Mapped["Service | None"] = relationship(back_populates="daily_consumptions")
