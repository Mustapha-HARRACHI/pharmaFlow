"""add article risk commercial lines

Revision ID: 20260705_0001
Revises: 20260704_0002
Create Date: 2026-07-05 00:00:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260705_0001"
down_revision: Union[str, None] = "20260704_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "article_risk_line",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("article_risk_id", sa.Integer(), nullable=False),
        sa.Column("id_article", sa.Integer(), nullable=False),
        sa.Column("idarticulo", sa.Integer(), nullable=True),
        sa.Column("nom_commercial", sa.Text(), nullable=True),
        sa.Column("lot", sa.String(length=255), nullable=True),
        sa.Column("depot_label", sa.Text(), nullable=True),
        sa.Column("stock", sa.Numeric(18, 3), nullable=False),
        sa.Column("prevision_qte", sa.Numeric(18, 3), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("risk_expiration_percentage", sa.Numeric(9, 3), nullable=True),
        sa.Column("remaining_at_expiry", sa.Numeric(18, 3), nullable=True),
        sa.Column("demand_until_expiry_qte", sa.Numeric(18, 3), nullable=True),
        sa.Column("interval_forecast_qte", sa.Numeric(18, 3), nullable=True),
        sa.Column("incoming_deficit_qte", sa.Numeric(18, 3), nullable=True),
        sa.Column("effective_stock_qte", sa.Numeric(18, 3), nullable=True),
        sa.Column("balance_qte", sa.Numeric(18, 3), nullable=True),
        sa.Column("manque_qte", sa.Numeric(18, 3), nullable=True),
        sa.Column("shortage_level", sa.String(length=16), nullable=True),
        sa.Column("shortage_rank", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expiry_risk_score", sa.Numeric(9, 6), nullable=True),
        sa.Column("calculation_status", sa.String(length=32), nullable=False),
        sa.Column("fefo_rank", sa.Integer(), nullable=False),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["article_risk_id"],
            ["article_risk.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["id_article"],
            ["articles.id_article"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_article_risk_line_article_risk_fefo",
        "article_risk_line",
        ["article_risk_id", "fefo_rank"],
    )
    op.create_index("ix_article_risk_line_id_article", "article_risk_line", ["id_article"])
    op.create_index("ix_article_risk_line_idarticulo", "article_risk_line", ["idarticulo"])
    op.create_index("ix_article_risk_line_expiry_date", "article_risk_line", ["expiry_date"])
    op.create_index("ix_article_risk_line_shortage_rank", "article_risk_line", ["shortage_rank"])


def downgrade() -> None:
    op.drop_index("ix_article_risk_line_shortage_rank", table_name="article_risk_line")
    op.drop_index("ix_article_risk_line_expiry_date", table_name="article_risk_line")
    op.drop_index("ix_article_risk_line_idarticulo", table_name="article_risk_line")
    op.drop_index("ix_article_risk_line_id_article", table_name="article_risk_line")
    op.drop_index("ix_article_risk_line_article_risk_fefo", table_name="article_risk_line")
    op.drop_table("article_risk_line")
