"""article import export workflow v2 schema updates

Revision ID: 20260510_0003
Revises: 20260508_0002
Create Date: 2026-05-10 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20260510_0003"
down_revision: Union[str, None] = "20260508_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("raw_data", sa.Column("depot", sa.String(length=255), nullable=True))
    op.add_column("raw_data", sa.Column("lot", sa.String(length=255), nullable=True))
    op.add_column("raw_data", sa.Column("date_permp", sa.String(length=120), nullable=True))
    op.add_column("raw_data", sa.Column("date_1er_entree", sa.String(length=120), nullable=True))
    op.add_column("raw_data", sa.Column("point_cmd", sa.String(length=120), nullable=True))
    op.add_column("raw_data", sa.Column("stockminimo", sa.String(length=120), nullable=True))
    op.add_column("raw_data", sa.Column("stockmaximo", sa.String(length=120), nullable=True))
    op.add_column("raw_data", sa.Column("stock", sa.String(length=120), nullable=True))

    op.add_column("article_items", sa.Column("lot", sa.String(length=255), nullable=True))
    op.add_column("article_items", sa.Column("date_permp", sa.Date(), nullable=True))
    op.add_column("article_items", sa.Column("date_1er_entree", sa.Date(), nullable=True))
    op.add_column("article_items", sa.Column("stock", sa.Numeric(precision=14, scale=4), nullable=True))
    op.add_column("article_items", sa.Column("pareto_classification", sa.String(length=64), nullable=True))
    op.add_column("article_items", sa.Column("atc", sa.String(length=64), nullable=True))
    op.add_column("article_items", sa.Column("cold_chain", sa.Boolean(), nullable=True))

    op.alter_column(
        "article_items",
        "family_code",
        existing_type=sa.String(length=120),
        type_=sa.Integer(),
        nullable=True,
        postgresql_using=(
            "CASE WHEN family_code ~ '^[[:space:]]*[0-9]+[[:space:]]*$' "
            "THEN trim(family_code)::integer ELSE NULL END"
        ),
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conname = 'uq_article_items_his_article_id'
                  AND conrelid = 'article_items'::regclass
            ) THEN
                ALTER TABLE article_items
                ADD CONSTRAINT uq_article_items_his_article_id UNIQUE (his_article_id);
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.alter_column(
        "article_items",
        "family_code",
        existing_type=sa.Integer(),
        type_=sa.String(length=120),
        nullable=True,
        postgresql_using="family_code::text",
    )

    op.drop_column("article_items", "cold_chain")
    op.drop_column("article_items", "atc")
    op.drop_column("article_items", "pareto_classification")
    op.drop_column("article_items", "stock")
    op.drop_column("article_items", "date_1er_entree")
    op.drop_column("article_items", "date_permp")
    op.drop_column("article_items", "lot")

    op.drop_column("raw_data", "stock")
    op.drop_column("raw_data", "stockmaximo")
    op.drop_column("raw_data", "stockminimo")
    op.drop_column("raw_data", "point_cmd")
    op.drop_column("raw_data", "date_1er_entree")
    op.drop_column("raw_data", "date_permp")
    op.drop_column("raw_data", "lot")
    op.drop_column("raw_data", "depot")
