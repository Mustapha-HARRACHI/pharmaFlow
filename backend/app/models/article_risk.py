from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class ArticleRisk(Base):
    """Cached Risks & Alerts row for one forecastable article."""

    __tablename__ = "article_risk"
    __table_args__ = (
        Index("ix_article_risk_nearest_expiry_shortage", "nearest_expiry_date", "shortage_rank"),
        Index("ix_article_risk_computed_at", "computed_at"),
        Index("ix_article_risk_coverage_version", "coverage_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_article: Mapped[int] = mapped_column(
        ForeignKey("articles.id_article", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    nomenclature: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    famille_code: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_total: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    prevision_qte: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    manque_qte: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    nearest_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    risk_expiration_percentage: Mapped[Decimal | None] = mapped_column(
        Numeric(9, 3),
        nullable=True,
    )
    shortage_level: Mapped[str] = mapped_column(String(16), nullable=False)
    shortage_rank: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    safety_stock: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    reorder_point: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    stock_min_trad: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    stock_max_trad: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    point_cmd_trad: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    reference_date: Mapped[date] = mapped_column(Date, nullable=False)
    coverage_version: Mapped[str] = mapped_column(String(160), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    commercial_lines: Mapped[list["ArticleRiskLine"]] = relationship(
        back_populates="article_risk",
        cascade="all, delete-orphan",
        order_by="ArticleRiskLine.fefo_rank",
    )


class ArticleRiskLine(Base):
    """Cached commercial detail row for one Risks & Alerts parent row."""

    __tablename__ = "article_risk_line"
    __table_args__ = (
        Index("ix_article_risk_line_article_risk_fefo", "article_risk_id", "fefo_rank"),
        Index("ix_article_risk_line_id_article", "id_article"),
        Index("ix_article_risk_line_idarticulo", "idarticulo"),
        Index("ix_article_risk_line_expiry_date", "expiry_date"),
        Index("ix_article_risk_line_shortage_rank", "shortage_rank"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    article_risk_id: Mapped[int] = mapped_column(
        ForeignKey("article_risk.id", ondelete="CASCADE"),
        nullable=False,
    )
    id_article: Mapped[int] = mapped_column(
        ForeignKey("articles.id_article", ondelete="CASCADE"),
        nullable=False,
    )
    idarticulo: Mapped[int | None] = mapped_column(Integer, nullable=True)
    nom_commercial: Mapped[str | None] = mapped_column(Text, nullable=True)
    lot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    depot_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    stock: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    prevision_qte: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    risk_expiration_percentage: Mapped[Decimal | None] = mapped_column(
        Numeric(9, 3),
        nullable=True,
    )
    remaining_at_expiry: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    demand_until_expiry_qte: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    interval_forecast_qte: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    incoming_deficit_qte: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    effective_stock_qte: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    balance_qte: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    manque_qte: Mapped[Decimal | None] = mapped_column(Numeric(18, 3), nullable=True)
    shortage_level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    shortage_rank: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expiry_risk_score: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    calculation_status: Mapped[str] = mapped_column(String(32), nullable=False)
    fefo_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    article_risk: Mapped[ArticleRisk] = relationship(back_populates="commercial_lines")
