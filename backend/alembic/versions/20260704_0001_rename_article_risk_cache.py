"""rename article risk cache

Revision ID: 20260704_0001
Revises: 20260702_0002
Create Date: 2026-07-04 00:00:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260704_0001"
down_revision: Union[str, None] = "20260702_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index("ix_article_risk_cache_famille_code", table_name="article_risk_cache")
    op.drop_index("ix_article_risk_cache_shortage_level", table_name="article_risk_cache")
    op.drop_index("ix_article_risk_cache_reference_date", table_name="article_risk_cache")
    op.drop_index("ix_article_risk_cache_nomenclature", table_name="article_risk_cache")
    op.drop_index("ix_article_risk_cache_nearest_expiry_date", table_name="article_risk_cache")
    op.drop_index("ix_article_risk_cache_id_article", table_name="article_risk_cache")
    op.drop_index("ix_article_risk_cache_computed_at", table_name="article_risk_cache")

    op.rename_table("article_risk_cache", "article_risk")
    op.drop_column("article_risk", "payload")
    op.add_column(
        "article_risk",
        sa.Column("shortage_rank", sa.Integer(), nullable=False, server_default="0"),
    )
    op.execute(
        """
        UPDATE article_risk
        SET
            shortage_level = CASE
                WHEN lower(trim(coalesce(shortage_level, ''))) = 'high' THEN 'Élevé'
                WHEN lower(trim(coalesce(shortage_level, ''))) = 'medium' THEN 'Moyen'
                WHEN lower(trim(coalesce(shortage_level, ''))) = 'low' THEN 'Faible'
                WHEN shortage_level IN ('Élevé', 'Moyen', 'Faible') THEN shortage_level
                ELSE 'Inconnu'
            END,
            shortage_rank = CASE
                WHEN lower(trim(coalesce(shortage_level, ''))) = 'high' THEN 3
                WHEN lower(trim(coalesce(shortage_level, ''))) = 'medium' THEN 2
                WHEN lower(trim(coalesce(shortage_level, ''))) = 'low' THEN 1
                WHEN shortage_level = 'Élevé' THEN 3
                WHEN shortage_level = 'Moyen' THEN 2
                WHEN shortage_level = 'Faible' THEN 1
                ELSE 0
            END
        """
    )
    op.alter_column("article_risk", "shortage_rank", server_default=None)

    op.create_index("ix_article_risk_id_article", "article_risk", ["id_article"], unique=True)
    op.create_index("ix_article_risk_nomenclature", "article_risk", ["nomenclature"])
    op.create_index("ix_article_risk_nearest_expiry_date", "article_risk", ["nearest_expiry_date"])
    op.create_index("ix_article_risk_shortage_rank", "article_risk", ["shortage_rank"])
    op.create_index("ix_article_risk_nearest_expiry_shortage", "article_risk", ["nearest_expiry_date", "shortage_rank"])
    op.create_index("ix_article_risk_computed_at", "article_risk", ["computed_at"])
    op.create_index("ix_article_risk_coverage_version", "article_risk", ["coverage_version"])


def downgrade() -> None:
    op.drop_index("ix_article_risk_coverage_version", table_name="article_risk")
    op.drop_index("ix_article_risk_computed_at", table_name="article_risk")
    op.drop_index("ix_article_risk_nearest_expiry_shortage", table_name="article_risk")
    op.drop_index("ix_article_risk_shortage_rank", table_name="article_risk")
    op.drop_index("ix_article_risk_nearest_expiry_date", table_name="article_risk")
    op.drop_index("ix_article_risk_nomenclature", table_name="article_risk")
    op.drop_index("ix_article_risk_id_article", table_name="article_risk")

    op.add_column(
        "article_risk",
        sa.Column("payload", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
    )
    op.alter_column("article_risk", "payload", server_default=None)
    op.drop_column("article_risk", "shortage_rank")
    op.rename_table("article_risk", "article_risk_cache")

    op.create_index("ix_article_risk_cache_computed_at", "article_risk_cache", ["computed_at"])
    op.create_index("ix_article_risk_cache_id_article", "article_risk_cache", ["id_article"])
    op.create_index("ix_article_risk_cache_nearest_expiry_date", "article_risk_cache", ["nearest_expiry_date"])
    op.create_index("ix_article_risk_cache_nomenclature", "article_risk_cache", ["nomenclature"])
    op.create_index("ix_article_risk_cache_reference_date", "article_risk_cache", ["reference_date"])
    op.create_index("ix_article_risk_cache_shortage_level", "article_risk_cache", ["shortage_level"])
    op.create_index("ix_article_risk_cache_famille_code", "article_risk_cache", ["famille_code"])
