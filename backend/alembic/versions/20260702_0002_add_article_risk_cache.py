"""add article risk cache

Revision ID: 20260702_0002
Revises: 20260702_0001
Create Date: 2026-07-02 00:00:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260702_0002"
down_revision: Union[str, None] = "20260702_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "article_risk_cache",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("id_article", sa.Integer(), nullable=False),
        sa.Column("nomenclature", sa.Text(), nullable=False),
        sa.Column("famille_code", sa.Integer(), nullable=False),
        sa.Column("stock_total", sa.Numeric(18, 3), nullable=False),
        sa.Column("prevision_qte", sa.Numeric(18, 3), nullable=True),
        sa.Column("manque_qte", sa.Numeric(18, 3), nullable=True),
        sa.Column("nearest_expiry_date", sa.Date(), nullable=True),
        sa.Column("risk_expiration_percentage", sa.Numeric(9, 3), nullable=True),
        sa.Column("shortage_level", sa.String(length=16), nullable=False),
        sa.Column("safety_stock", sa.Numeric(18, 3), nullable=False),
        sa.Column("reorder_point", sa.Numeric(18, 3), nullable=False),
        sa.Column("reference_date", sa.Date(), nullable=False),
        sa.Column("coverage_version", sa.String(length=160), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["id_article"],
            ["articles.id_article"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id_article"),
    )
    op.create_index("ix_article_risk_cache_computed_at", "article_risk_cache", ["computed_at"])
    op.create_index("ix_article_risk_cache_id_article", "article_risk_cache", ["id_article"])
    op.create_index("ix_article_risk_cache_nearest_expiry_date", "article_risk_cache", ["nearest_expiry_date"])
    op.create_index("ix_article_risk_cache_nomenclature", "article_risk_cache", ["nomenclature"])
    op.create_index("ix_article_risk_cache_reference_date", "article_risk_cache", ["reference_date"])
    op.create_index("ix_article_risk_cache_shortage_level", "article_risk_cache", ["shortage_level"])
    op.create_index("ix_article_risk_cache_famille_code", "article_risk_cache", ["famille_code"])


def downgrade() -> None:
    op.drop_index("ix_article_risk_cache_famille_code", table_name="article_risk_cache")
    op.drop_index("ix_article_risk_cache_shortage_level", table_name="article_risk_cache")
    op.drop_index("ix_article_risk_cache_reference_date", table_name="article_risk_cache")
    op.drop_index("ix_article_risk_cache_nomenclature", table_name="article_risk_cache")
    op.drop_index("ix_article_risk_cache_nearest_expiry_date", table_name="article_risk_cache")
    op.drop_index("ix_article_risk_cache_id_article", table_name="article_risk_cache")
    op.drop_index("ix_article_risk_cache_computed_at", table_name="article_risk_cache")
    op.drop_table("article_risk_cache")
