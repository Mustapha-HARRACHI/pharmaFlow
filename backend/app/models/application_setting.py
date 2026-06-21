from __future__ import annotations

from datetime import datetime
from typing import Any, TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class ApplicationSetting(Base):
    """Global, non-secret application setting."""

    __tablename__ = "application_settings"

    id_setting: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    key: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        unique=True,
    )
    value: Mapped[Any] = mapped_column(JSON, nullable=False)
    value_type: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id_user", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    updated_by: Mapped["User | None"] = relationship(
        back_populates="updated_application_settings",
    )
