"""synchronize users primary-key sequence

Revision ID: 20260621_0001
Revises: 20260620_0001
Create Date: 2026-06-21 00:00:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260621_0001"
down_revision: Union[str, None] = "20260620_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute(
        sa.text(
            "SELECT setval("
            "pg_get_serial_sequence('users', 'id_user'), "
            "COALESCE((SELECT MAX(id_user) FROM users), 1), "
            "(SELECT COUNT(*) > 0 FROM users)"
            ")"
        )
    )


def downgrade() -> None:
    # Sequence synchronization is a data repair and is safe to leave in place.
    pass
