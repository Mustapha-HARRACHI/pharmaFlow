"""create previsions

Revision ID: 20260618_0001
Revises: 20260613_0001
Create Date: 2026-06-18 00:00:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20260618_0001"
down_revision: Union[str, None] = "20260613_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "previsions",
        sa.Column("id_prevision", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("id_article", sa.Integer(), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("week_end", sa.Date(), nullable=False),
        sa.Column("qte_prevue", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("classe", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("history_until_week_end", sa.Date(), nullable=False),
        sa.Column("source_consumption_count", sa.Integer(), nullable=False),
        sa.Column(
            "source_consumption_total_qte",
            sa.Numeric(precision=20, scale=3),
            nullable=False,
        ),
        sa.Column("stock_securite", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("point_cmd", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.CheckConstraint(
            "point_cmd >= 0",
            name=op.f("ck_previsions_point_cmd_non_negative"),
        ),
        sa.CheckConstraint(
            "qte_prevue >= 0",
            name=op.f("ck_previsions_qte_prevue_non_negative"),
        ),
        sa.CheckConstraint(
            "source_consumption_count >= 0",
            name=op.f("ck_previsions_source_consumption_count_non_negative"),
        ),
        sa.CheckConstraint(
            "source_consumption_total_qte >= 0",
            name=op.f("ck_previsions_source_consumption_total_qte_non_negative"),
        ),
        sa.CheckConstraint(
            "stock_securite >= 0",
            name=op.f("ck_previsions_stock_securite_non_negative"),
        ),
        sa.CheckConstraint(
            "week_end >= week_start",
            name=op.f("ck_previsions_week_bounds"),
        ),
        sa.ForeignKeyConstraint(
            ["id_article"],
            ["articles.id_article"],
            name=op.f("fk_previsions_id_article_articles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id_prevision", name=op.f("pk_previsions")),
        sa.UniqueConstraint(
            "id_article",
            "model_name",
            "history_until_week_end",
            "source_consumption_count",
            "source_consumption_total_qte",
            "week_start",
            name="uq_previsions_article_model_source_week",
        ),
    )
    op.create_index(
        "ix_previsions_article_model_source",
        "previsions",
        [
            "id_article",
            "model_name",
            "history_until_week_end",
            "source_consumption_count",
            "source_consumption_total_qte",
        ],
        unique=False,
    )
    op.create_index(
        "ix_previsions_id_article_week_start",
        "previsions",
        ["id_article", "week_start"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_previsions_id_article_week_start", table_name="previsions")
    op.drop_index("ix_previsions_article_model_source", table_name="previsions")
    op.drop_table("previsions")
