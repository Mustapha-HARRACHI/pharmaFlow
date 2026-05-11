from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class ConsumptionData(Base):
    __tablename__ = "consumptions_data"

    id: Mapped[int] = mapped_column(primary_key=True)
    import_batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=True, index=True
    )
    code_dci: Mapped[str | None] = mapped_column(String(120), nullable=True)
    dci: Mapped[str | None] = mapped_column(String(255), nullable=True)
    numero: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    idarticulo: Mapped[str | None] = mapped_column(String(120), nullable=True)
    familia: Mapped[int | None] = mapped_column(Integer, nullable=True)
    grupo: Mapped[str | None] = mapped_column(String(120), nullable=True)
    subgrupo: Mapped[int | None] = mapped_column(Integer, nullable=True)
    article: Mapped[str | None] = mapped_column(Text, nullable=True)
    qte: Mapped[int | None] = mapped_column(Integer, nullable=True)
    service_id: Mapped[int | None] = mapped_column(ForeignKey("services.id", ondelete="SET NULL"), nullable=True)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)

    import_batch: Mapped["ImportBatch | None"] = relationship(back_populates="consumptions_data")
    service: Mapped["Service | None"] = relationship(back_populates="consumptions_data")
