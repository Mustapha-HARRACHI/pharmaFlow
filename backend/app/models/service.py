from __future__ import annotations

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Service(Base):
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)

    daily_consumptions: Mapped[list["DailyConsumption"]] = relationship(back_populates="service")
    consumptions_data: Mapped[list["ConsumptionData"]] = relationship(back_populates="service")
