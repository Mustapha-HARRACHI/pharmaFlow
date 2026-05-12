"""add is_active to article_items for soft delete

Revision ID: 20260511_0006
Revises: 20260511_0005
Create Date: 2026-05-11 01:20:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20260511_0006"
down_revision: Union[str, None] = "20260511_0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "article_items",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.create_index(op.f("ix_article_items_is_active"), "article_items", ["is_active"], unique=False)
    op.execute("UPDATE article_items SET is_active = true WHERE is_active IS NULL;")


def downgrade() -> None:
    op.drop_index(op.f("ix_article_items_is_active"), table_name="article_items")
    op.drop_column("article_items", "is_active")

