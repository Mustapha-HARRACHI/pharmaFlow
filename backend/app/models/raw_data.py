from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class RawData(Base):
    __tablename__ = "raw_data"

    id: Mapped[int] = mapped_column(primary_key=True)
    import_batch_id: Mapped[int] = mapped_column(
        ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code_dci: Mapped[str | None] = mapped_column(String(120), nullable=True)
    dci: Mapped[str | None] = mapped_column(String(255), nullable=True)
    numero: Mapped[str | None] = mapped_column(String(120), nullable=True)
    fecha: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    idarticulo: Mapped[str | None] = mapped_column(String(120), nullable=True)
    familia: Mapped[str | None] = mapped_column(String(120), nullable=True)
    grupo: Mapped[str | None] = mapped_column(String(120), nullable=True)
    subgrupo: Mapped[str | None] = mapped_column(String(120), nullable=True)
    article: Mapped[str | None] = mapped_column(Text, nullable=True)
    qte: Mapped[str | None] = mapped_column(String(120), nullable=True)
    service: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    import_batch: Mapped["ImportBatch"] = relationship(back_populates="raw_rows")
