"""add article image path

Revision ID: 20260625_0001
Revises: 20260621_0003
Create Date: 2026-06-25 00:00:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260625_0001"
down_revision: Union[str, None] = "20260621_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("articles", sa.Column("image_path", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("articles", "image_path")
