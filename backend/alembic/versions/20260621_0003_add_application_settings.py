"""add application settings

Revision ID: 20260621_0003
Revises: 20260621_0002
Create Date: 2026-06-21 00:00:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260621_0003"
down_revision: Union[str, None] = "20260621_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


APPLICATION_SETTINGS = [
    {
        "key": "forecastable_family_code",
        "value": 900,
        "value_type": "integer",
        "description": "Code de la famille d'articles prévisionnable.",
    },
    {
        "key": "forecastable_family_label",
        "value": "Médicaments",
        "value_type": "string",
        "description": "Libellé de la famille d'articles prévisionnable.",
    },
    {
        "key": "expiry_critical_percentage",
        "value": 70,
        "value_type": "integer",
        "description": "Pourcentage indiquant un niveau critique de péremption.",
    },
    {
        "key": "near_expiry_horizon_days",
        "value": 30,
        "value_type": "integer",
        "description": "Horizon en jours utilisé pour qualifier une péremption proche.",
    },
    {
        "key": "default_forecast_horizon_weeks",
        "value": 12,
        "value_type": "integer",
        "description": "Horizon de prévision par défaut en semaines.",
    },
    {
        "key": "dashboard_priority_limit",
        "value": 5,
        "value_type": "integer",
        "description": "Nombre d'articles prioritaires à présenter au tableau de bord.",
    },
    {
        "key": "notification_priority_limit",
        "value": 15,
        "value_type": "integer",
        "description": "Nombre maximal de notifications prioritaires.",
    },
]


def upgrade() -> None:
    op.create_table(
        "application_settings",
        sa.Column("id_setting", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("key", sa.String(length=120), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("value_type", sa.String(length=32), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("updated_by_user_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id_user"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id_setting"),
        sa.UniqueConstraint("key"),
    )
    op.create_index(
        op.f("ix_application_settings_updated_by_user_id"),
        "application_settings",
        ["updated_by_user_id"],
        unique=False,
    )

    settings_table = sa.table(
        "application_settings",
        sa.column("key", sa.String()),
        sa.column("value", sa.JSON()),
        sa.column("value_type", sa.String()),
        sa.column("description", sa.String()),
    )
    op.bulk_insert(settings_table, APPLICATION_SETTINGS)


def downgrade() -> None:
    op.drop_index(
        op.f("ix_application_settings_updated_by_user_id"),
        table_name="application_settings",
    )
    op.drop_table("application_settings")
