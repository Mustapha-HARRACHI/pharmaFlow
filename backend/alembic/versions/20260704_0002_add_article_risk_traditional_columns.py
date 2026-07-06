"""add article risk traditional columns

Revision ID: 20260704_0002
Revises: 20260704_0001
Create Date: 2026-07-04 00:00:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260704_0002"
down_revision: Union[str, None] = "20260704_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "article_risk",
        sa.Column("stock_min_trad", sa.Numeric(18, 3), nullable=True),
    )
    op.add_column(
        "article_risk",
        sa.Column("stock_max_trad", sa.Numeric(18, 3), nullable=True),
    )
    op.add_column(
        "article_risk",
        sa.Column("point_cmd_trad", sa.Numeric(18, 3), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("article_risk", "point_cmd_trad")
    op.drop_column("article_risk", "stock_max_trad")
    op.drop_column("article_risk", "stock_min_trad")
