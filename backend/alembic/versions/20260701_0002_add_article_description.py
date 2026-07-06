"""add article description

Revision ID: 20260701_0002
Revises: 20260701_0001
Create Date: 2026-07-01 00:00:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260701_0002"
down_revision: Union[str, None] = "20260701_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("articles", sa.Column("description", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("articles", "description")
