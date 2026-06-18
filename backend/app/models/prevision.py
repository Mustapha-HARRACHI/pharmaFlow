from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Prevision(Base):
    """Stored weekly forecast values for one article and source history."""

    __tablename__ = "previsions"
    __table_args__ = (
        UniqueConstraint(
            "id_article",
            "model_name",
            "history_until_week_end",
            "source_consumption_count",
            "source_consumption_total_qte",
            "week_start",
            name="uq_previsions_article_model_source_week",
        ),
        Index(
            "ix_previsions_id_article_week_start",
            "id_article",
            "week_start",
        ),
        Index(
            "ix_previsions_article_model_source",
            "id_article",
            "model_name",
            "history_until_week_end",
            "source_consumption_count",
            "source_consumption_total_qte",
        ),
        CheckConstraint("week_end >= week_start", name="week_bounds"),
        CheckConstraint("qte_prevue >= 0", name="qte_prevue_non_negative"),
        CheckConstraint("stock_securite >= 0", name="stock_securite_non_negative"),
        CheckConstraint("point_cmd >= 0", name="point_cmd_non_negative"),
        CheckConstraint(
            "source_consumption_count >= 0",
            name="source_consumption_count_non_negative",
        ),
        CheckConstraint(
            "source_consumption_total_qte >= 0",
            name="source_consumption_total_qte_non_negative",
        ),
    )

    id_prevision: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    id_article: Mapped[int] = mapped_column(
        ForeignKey("articles.id_article", ondelete="CASCADE"),
        nullable=False,
    )
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    week_end: Mapped[date] = mapped_column(Date, nullable=False)
    qte_prevue: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    classe: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    history_until_week_end: Mapped[date] = mapped_column(Date, nullable=False)
    source_consumption_count: Mapped[int] = mapped_column(Integer, nullable=False)
    source_consumption_total_qte: Mapped[Decimal] = mapped_column(
        Numeric(20, 3),
        nullable=False,
    )
    stock_securite: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    point_cmd: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
