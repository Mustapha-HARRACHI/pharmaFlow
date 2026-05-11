from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    rows_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    imported_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    imported_by_user: Mapped["User | None"] = relationship(back_populates="import_batches")
    raw_rows: Mapped[list["RawData"]] = relationship(
        back_populates="import_batch", cascade="all, delete-orphan"
    )
    consumptions_data: Mapped[list["ConsumptionData"]] = relationship(
        back_populates="import_batch",
        cascade="all, delete-orphan",
    )
    daily_consumptions: Mapped[list["DailyConsumption"]] = relationship(back_populates="import_batch")
