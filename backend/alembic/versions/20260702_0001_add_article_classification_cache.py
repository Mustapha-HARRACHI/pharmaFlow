"""add article classification cache

Revision ID: 20260702_0001
Revises: 20260701_0002
Create Date: 2026-07-02 00:00:00.000000

"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260702_0001"
down_revision: Union[str, None] = "20260701_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("articles", sa.Column("atc_code", sa.String(length=20), nullable=True))
    op.add_column("articles", sa.Column("therapy_class", sa.String(length=255), nullable=True))
    op.add_column("articles", sa.Column("abc_class", sa.String(length=1), nullable=True))
    op.add_column("articles", sa.Column("classification_updated_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_articles_atc_code", "articles", ["atc_code"])
    op.create_index("ix_articles_therapy_class", "articles", ["therapy_class"])
    op.create_index("ix_articles_abc_class", "articles", ["abc_class"])
    op.create_index("ix_articles_classification_updated_at", "articles", ["classification_updated_at"])


def downgrade() -> None:
    op.drop_index("ix_articles_classification_updated_at", table_name="articles")
    op.drop_index("ix_articles_abc_class", table_name="articles")
    op.drop_index("ix_articles_therapy_class", table_name="articles")
    op.drop_index("ix_articles_atc_code", table_name="articles")
    op.drop_column("articles", "classification_updated_at")
    op.drop_column("articles", "abc_class")
    op.drop_column("articles", "therapy_class")
    op.drop_column("articles", "atc_code")
