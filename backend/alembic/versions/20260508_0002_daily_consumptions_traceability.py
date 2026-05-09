"""add import batch traceability to daily consumptions

Revision ID: 20260508_0002
Revises: 20260508_0001
Create Date: 2026-05-08 00:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20260508_0002"
down_revision: Union[str, None] = "20260508_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("daily_consumptions", sa.Column("import_batch_id", sa.Integer(), nullable=True))
    op.create_index(
        op.f("ix_daily_consumptions_import_batch_id"),
        "daily_consumptions",
        ["import_batch_id"],
        unique=False,
    )
    op.create_foreign_key(
        op.f("fk_daily_consumptions_import_batch_id_import_batches"),
        "daily_consumptions",
        "import_batches",
        ["import_batch_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.drop_constraint("uq_daily_consumptions_by_day_item_service", "daily_consumptions", type_="unique")
    op.create_unique_constraint(
        "uq_daily_consumptions_by_batch_day_item_service",
        "daily_consumptions",
        ["import_batch_id", "consumption_date", "item_id", "service_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_daily_consumptions_by_batch_day_item_service", "daily_consumptions", type_="unique")
    op.create_unique_constraint(
        "uq_daily_consumptions_by_day_item_service",
        "daily_consumptions",
        ["consumption_date", "item_id", "service_id"],
    )
    op.drop_constraint(op.f("fk_daily_consumptions_import_batch_id_import_batches"), "daily_consumptions", type_="foreignkey")
    op.drop_index(op.f("ix_daily_consumptions_import_batch_id"), table_name="daily_consumptions")
    op.drop_column("daily_consumptions", "import_batch_id")
