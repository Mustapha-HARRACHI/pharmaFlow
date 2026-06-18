from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)

from app.models import Prevision


def test_prevision_model_has_required_columns_and_types() -> None:
    table = Prevision.__table__

    assert table.name == "previsions"
    assert set(table.columns) == {
        table.c.id_prevision,
        table.c.id_article,
        table.c.week_start,
        table.c.week_end,
        table.c.qte_prevue,
        table.c.model_name,
        table.c.classe,
        table.c.created_at,
        table.c.history_until_week_end,
        table.c.source_consumption_count,
        table.c.source_consumption_total_qte,
        table.c.stock_securite,
        table.c.point_cmd,
    }
    assert isinstance(table.c.id_prevision.type, Integer)
    assert table.c.id_prevision.primary_key is True
    assert isinstance(table.c.id_article.type, Integer)
    assert isinstance(table.c.week_start.type, Date)
    assert isinstance(table.c.week_end.type, Date)
    assert isinstance(table.c.qte_prevue.type, Numeric)
    assert (table.c.qte_prevue.type.precision, table.c.qte_prevue.type.scale) == (18, 3)
    assert isinstance(table.c.model_name.type, String)
    assert table.c.model_name.type.length == 128
    assert isinstance(table.c.classe.type, String)
    assert table.c.classe.type.length == 32
    assert isinstance(table.c.created_at.type, DateTime)
    assert table.c.created_at.type.timezone is True
    assert table.c.created_at.server_default is not None
    assert isinstance(table.c.history_until_week_end.type, Date)
    assert isinstance(table.c.source_consumption_count.type, Integer)
    assert isinstance(table.c.source_consumption_total_qte.type, Numeric)
    assert (
        table.c.source_consumption_total_qte.type.precision,
        table.c.source_consumption_total_qte.type.scale,
    ) == (20, 3)
    assert isinstance(table.c.stock_securite.type, Numeric)
    assert (table.c.stock_securite.type.precision, table.c.stock_securite.type.scale) == (18, 3)
    assert isinstance(table.c.point_cmd.type, Numeric)
    assert (table.c.point_cmd.type.precision, table.c.point_cmd.type.scale) == (18, 3)


def test_prevision_model_has_foreign_key_unique_constraint_indexes_and_checks() -> None:
    table = Prevision.__table__
    foreign_keys = list(table.c.id_article.foreign_keys)
    unique_constraints = {
        constraint.name: tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    indexes = {
        index.name: tuple(column.name for column in index.columns)
        for index in table.indexes
    }
    checks = {
        constraint.name: str(constraint.sqltext)
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }

    assert len(foreign_keys) == 1
    assert foreign_keys[0].target_fullname == "articles.id_article"
    assert foreign_keys[0].ondelete == "CASCADE"
    assert unique_constraints["uq_previsions_article_model_source_week"] == (
        "id_article",
        "model_name",
        "history_until_week_end",
        "source_consumption_count",
        "source_consumption_total_qte",
        "week_start",
    )
    assert indexes == {
        "ix_previsions_id_article_week_start": ("id_article", "week_start"),
        "ix_previsions_article_model_source": (
            "id_article",
            "model_name",
            "history_until_week_end",
            "source_consumption_count",
            "source_consumption_total_qte",
        ),
    }
    assert checks == {
        "ck_previsions_week_bounds": "week_end >= week_start",
        "ck_previsions_qte_prevue_non_negative": "qte_prevue >= 0",
        "ck_previsions_stock_securite_non_negative": "stock_securite >= 0",
        "ck_previsions_point_cmd_non_negative": "point_cmd >= 0",
        "ck_previsions_source_consumption_count_non_negative": (
            "source_consumption_count >= 0"
        ),
        "ck_previsions_source_consumption_total_qte_non_negative": (
            "source_consumption_total_qte >= 0"
        ),
    }
