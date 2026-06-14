"""update consommations primary key

Revision ID: 20260613_0001
Revises: 20260601_0001
Create Date: 2026-06-13 00:00:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20260613_0001"
down_revision: Union[str, None] = "20260601_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    dialect_name = bind.dialect.name

    op.drop_constraint(op.f("pk_consommations"), "consommations", type_="primary")

    op.add_column("consommations", sa.Column("id_consommation", sa.Integer(), nullable=True))
    if dialect_name == "postgresql":
        op.execute(sa.text("CREATE SEQUENCE IF NOT EXISTS consommations_id_consommation_seq"))
        op.execute(
            sa.text(
                "ALTER TABLE consommations "
                "ALTER COLUMN id_consommation SET DEFAULT nextval('consommations_id_consommation_seq')"
            )
        )
        op.execute(
            sa.text(
                "UPDATE consommations "
                "SET id_consommation = nextval('consommations_id_consommation_seq') "
                "WHERE id_consommation IS NULL"
            )
        )
        op.execute(
            sa.text(
                "SELECT setval("
                "'consommations_id_consommation_seq', "
                "COALESCE((SELECT MAX(id_consommation) FROM consommations), 1), "
                "(SELECT MAX(id_consommation) IS NOT NULL FROM consommations)"
                ")"
            )
        )
        op.execute(
            sa.text(
                "ALTER SEQUENCE consommations_id_consommation_seq "
                "OWNED BY consommations.id_consommation"
            )
        )
    else:
        op.execute(
            sa.text(
                "UPDATE consommations "
                "SET id_consommation = rowid "
                "WHERE id_consommation IS NULL"
            )
        )

    op.alter_column("consommations", "id_consommation", nullable=False)
    op.create_primary_key(op.f("pk_consommations"), "consommations", ["id_consommation"])

    op.add_column("consommations", sa.Column("famille_code", sa.Integer(), nullable=True))
    if hasattr(bind, "scalar"):
        existing_rows = bind.scalar(sa.text("SELECT COUNT(*) FROM consommations"))
        if existing_rows:
            raise RuntimeError(
                "consommations.famille_code is required but cannot be backfilled from the current schema. "
                "Backfill or clear existing consommation rows before running this migration."
            )
    op.alter_column("consommations", "famille_code", nullable=False)
    op.create_index(op.f("ix_consommations_famille_code"), "consommations", ["famille_code"], unique=False)
    op.create_index(op.f("ix_consommations_article"), "consommations", ["article"], unique=False)

    op.alter_column(
        "consommations",
        "qte",
        existing_type=sa.Integer(),
        type_=sa.Numeric(18, 3),
        existing_nullable=False,
        postgresql_using="qte::numeric(18, 3)",
    )


def downgrade() -> None:
    op.alter_column(
        "consommations",
        "qte",
        existing_type=sa.Numeric(18, 3),
        type_=sa.Integer(),
        existing_nullable=False,
        postgresql_using="qte::integer",
    )

    op.drop_index(op.f("ix_consommations_article"), table_name="consommations")
    op.drop_index(op.f("ix_consommations_famille_code"), table_name="consommations")
    op.drop_column("consommations", "famille_code")

    op.drop_constraint(op.f("pk_consommations"), "consommations", type_="primary")
    op.create_primary_key(
        op.f("pk_consommations"),
        "consommations",
        ["article", "date_consommation"],
    )

    op.drop_column("consommations", "id_consommation")
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("DROP SEQUENCE IF EXISTS consommations_id_consommation_seq"))
