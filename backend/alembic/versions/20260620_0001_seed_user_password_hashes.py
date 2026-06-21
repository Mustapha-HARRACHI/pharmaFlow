"""seed user password hashes

Revision ID: 20260620_0001
Revises: 20260618_0001
Create Date: 2026-06-20 00:00:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260620_0001"
down_revision: Union[str, None] = "20260618_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


USER_PASSWORD_HASHES = {
    "admin_principal": "$2b$12$y0z2W3PL8nHd.zzd8rLvze7cUSvFE1IzbUucZtu3Nn7zC6q/R3GMu",
    "chef_pharmacie": "$2b$12$xuXiFe9qN4gLonp8jIL0QOR5izAEmbusRylV2An.SoaeslK8YYTfG",
    "assistant_stock": "$2b$12$1pBC8dPVBc9PWUlgVUKg9OfKl8WXrfjZeIUyC3Cc4ZDSdg/Lj4qE6",
}


def upgrade() -> None:
    connection = op.get_bind()
    statement = sa.text(
        "UPDATE users "
        "SET hashed_password = :hashed_password "
        "WHERE username = :username"
    )
    for username, hashed_password in USER_PASSWORD_HASHES.items():
        connection.execute(
            statement,
            {
                "username": username,
                "hashed_password": hashed_password,
            },
        )


def downgrade() -> None:
    connection = op.get_bind()
    statement = sa.text(
        "UPDATE users "
        "SET hashed_password = NULL "
        "WHERE username = :username AND hashed_password = :hashed_password"
    )
    for username, hashed_password in USER_PASSWORD_HASHES.items():
        connection.execute(
            statement,
            {
                "username": username,
                "hashed_password": hashed_password,
            },
        )
