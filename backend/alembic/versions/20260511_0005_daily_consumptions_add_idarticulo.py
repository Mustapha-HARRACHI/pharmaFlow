"""add idarticulo to daily consumptions

Revision ID: 20260511_0005
Revises: 20260511_0004
Create Date: 2026-05-11 00:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20260511_0005"
down_revision: Union[str, None] = "20260511_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("daily_consumptions", sa.Column("idarticulo", sa.String(length=120), nullable=True))
    op.create_index(op.f("ix_daily_consumptions_idarticulo"), "daily_consumptions", ["idarticulo"], unique=False)

    op.execute(
        """
        UPDATE daily_consumptions dc
        SET idarticulo = ai.his_article_id
        FROM article_items ai
        WHERE dc.item_id = ai.id
          AND dc.idarticulo IS NULL;
        """
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_daily_consumptions_idarticulo"), table_name="daily_consumptions")
    op.drop_column("daily_consumptions", "idarticulo")

