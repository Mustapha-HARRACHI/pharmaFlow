"""add consumptions_data and cleanup raw/article columns

Revision ID: 20260511_0004
Revises: 20260510_0003
Create Date: 2026-05-11 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20260511_0004"
down_revision: Union[str, None] = "20260510_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "consumptions_data",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("import_batch_id", sa.Integer(), nullable=True),
        sa.Column("code_dci", sa.String(length=120), nullable=True),
        sa.Column("dci", sa.String(length=255), nullable=True),
        sa.Column("numero", sa.Integer(), nullable=True),
        sa.Column("fecha", sa.Date(), nullable=True),
        sa.Column("idarticulo", sa.String(length=120), nullable=True),
        sa.Column("familia", sa.Integer(), nullable=True),
        sa.Column("grupo", sa.String(length=120), nullable=True),
        sa.Column("subgrupo", sa.Integer(), nullable=True),
        sa.Column("article", sa.Text(), nullable=True),
        sa.Column("qte", sa.Integer(), nullable=True),
        sa.Column("service_id", sa.Integer(), nullable=True),
        sa.Column("cost", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["import_batches.id"],
            name=op.f("fk_consumptions_data_import_batch_id_import_batches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["service_id"], ["services.id"], name=op.f("fk_consumptions_data_service_id_services"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consumptions_data")),
    )
    op.create_index(op.f("ix_consumptions_data_import_batch_id"), "consumptions_data", ["import_batch_id"], unique=False)
    op.create_index(op.f("ix_consumptions_data_fecha"), "consumptions_data", ["fecha"], unique=False)

    op.execute(
        """
        INSERT INTO consumptions_data (
            import_batch_id,
            code_dci,
            dci,
            numero,
            fecha,
            idarticulo,
            familia,
            grupo,
            subgrupo,
            article,
            qte,
            service_id,
            cost
        )
        SELECT
            rd.import_batch_id,
            rd.code_dci,
            rd.dci,
            CASE
                WHEN rd.numero IS NOT NULL AND trim(rd.numero) ~ '^[0-9]+$'
                    THEN trim(rd.numero)::integer
                ELSE NULL
            END AS numero,
            CASE
                WHEN rd.fecha IS NOT NULL
                    THEN (rd.fecha AT TIME ZONE 'UTC')::date
                ELSE NULL
            END AS fecha,
            rd.idarticulo,
            CASE
                WHEN rd.familia IS NOT NULL AND trim(rd.familia) ~ '^[0-9]+$'
                    THEN trim(rd.familia)::integer
                ELSE NULL
            END AS familia,
            rd.grupo,
            CASE
                WHEN rd.subgrupo IS NOT NULL AND trim(rd.subgrupo) ~ '^[0-9]+$'
                    THEN trim(rd.subgrupo)::integer
                ELSE NULL
            END AS subgrupo,
            rd.article,
            CASE
                WHEN rd.qte IS NOT NULL
                    AND replace(trim(rd.qte), ',', '.') ~ '^[0-9]+(\\.[0-9]+)?$'
                    THEN round(replace(trim(rd.qte), ',', '.')::numeric)::integer
                ELSE NULL
            END AS qte,
            s.id AS service_id,
            NULL::numeric AS cost
        FROM raw_data rd
        LEFT JOIN services s
            ON lower(s.name) = lower(rd.service)
        WHERE rd.numero IS NOT NULL
           OR rd.fecha IS NOT NULL
           OR rd.qte IS NOT NULL
           OR rd.service IS NOT NULL;
        """
    )

    op.drop_column("raw_data", "service")
    op.drop_column("raw_data", "qte")
    op.drop_column("raw_data", "fecha")
    op.drop_column("raw_data", "numero")

    op.execute(
        """
        UPDATE raw_data
        SET date_1er_entree = regexp_replace(
            date_1er_entree,
            '(?:[T ]00:00:00(?:\\.0+)?)$',
            ''
        )
        WHERE date_1er_entree ~ '(?:[T ]00:00:00(?:\\.0+)?)$';
        """
    )

    op.drop_column("article_items", "subgroup_code")
    op.drop_column("article_items", "group_code")
    op.drop_column("article_items", "dci_name")
    op.drop_column("article_items", "dci_code")


def downgrade() -> None:
    op.add_column("article_items", sa.Column("dci_code", sa.String(length=120), nullable=True))
    op.add_column("article_items", sa.Column("dci_name", sa.String(length=255), nullable=True))
    op.add_column("article_items", sa.Column("group_code", sa.String(length=120), nullable=True))
    op.add_column("article_items", sa.Column("subgroup_code", sa.String(length=120), nullable=True))

    op.add_column("raw_data", sa.Column("numero", sa.String(length=120), nullable=True))
    op.add_column("raw_data", sa.Column("fecha", sa.DateTime(timezone=True), nullable=True))
    op.add_column("raw_data", sa.Column("qte", sa.String(length=120), nullable=True))
    op.add_column("raw_data", sa.Column("service", sa.String(length=255), nullable=True))

    op.drop_index(op.f("ix_consumptions_data_import_batch_id"), table_name="consumptions_data")
    op.drop_index(op.f("ix_consumptions_data_fecha"), table_name="consumptions_data")
    op.drop_table("consumptions_data")
