from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from app.schemas.imports import ImportClass
from app.services.import_processing_service import to_python_date_or_none


@dataclass(frozen=True)
class AggregationResult:
    dataframe: pd.DataFrame
    rows_before: int
    rows_after: int
    rows_aggregated: int


def aggregate_consommations_dataframe(df: pd.DataFrame) -> AggregationResult:
    rows_before = int(len(df))
    working_df = df.copy()
    working_df["article"] = working_df["article"].astype(str).str.strip()
    working_df["date_consommation"] = working_df["date_consommation"].map(to_python_date_or_none)
    working_df["qte"] = pd.to_numeric(working_df["qte"], errors="coerce").fillna(0)

    aggregated_df = (
        working_df.groupby(["article", "date_consommation"], as_index=False, dropna=False)["qte"]
        .sum()
        .sort_values(["article", "date_consommation"])
        .reset_index(drop=True)
    )
    aggregated_df["qte"] = aggregated_df["qte"].map(_to_int_when_possible)

    rows_after = int(len(aggregated_df))
    return AggregationResult(
        dataframe=aggregated_df,
        rows_before=rows_before,
        rows_after=rows_after,
        rows_aggregated=int(rows_before - rows_after),
    )


def aggregate_articles_dataframe(df: pd.DataFrame) -> AggregationResult:
    rows_before = int(len(df))
    return AggregationResult(
        dataframe=df.copy(),
        rows_before=rows_before,
        rows_after=rows_before,
        rows_aggregated=0,
    )


def aggregate_dataframe(
    df: pd.DataFrame,
    import_class: ImportClass,
) -> AggregationResult:
    if import_class == ImportClass.articles:
        return aggregate_articles_dataframe(df)

    return aggregate_consommations_dataframe(df)


def _to_int_when_possible(value: object) -> int | float:
    if pd.isna(value):
        return 0

    numeric_value = float(value)
    if numeric_value.is_integer():
        return int(numeric_value)

    return numeric_value
