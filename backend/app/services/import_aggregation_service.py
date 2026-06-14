from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

import pandas as pd

from app.schemas.imports import ImportClass
from app.services.import_processing_service import to_python_date_or_none


@dataclass(frozen=True)
class AggregationResult:
    dataframe: pd.DataFrame
    rows_before: int
    rows_after: int
    rows_aggregated: int
    rejected_groups: int = 0
    returns_processed: int = 0
    negative_rows_ignored: int = 0


def aggregate_consommations_dataframe(df: pd.DataFrame) -> AggregationResult:
    rows_before = int(len(df))
    working_df = df.copy()
    group_columns = ["famille_code", "article", "date_consommation"]
    rows: list[dict[str, object]] = []
    negative_rows_ignored = 0

    if working_df.empty:
        return AggregationResult(
            dataframe=working_df.copy(),
            rows_before=0,
            rows_after=0,
            rows_aggregated=0,
        )

    working_df["famille_code"] = working_df["famille_code"].astype(int)
    working_df["article"] = working_df["article"].astype(str).str.strip()
    working_df["date_consommation"] = working_df["date_consommation"].map(to_python_date_or_none)
    working_df["qte"] = working_df["qte"].map(lambda value: Decimal(str(value).strip().replace(",", ".")))
    negative_rows_ignored = int((working_df["qte"] < 0).sum())
    working_df = working_df.loc[working_df["qte"] >= 0].copy()

    for key, group in working_df.groupby(group_columns, sort=True, dropna=False):
        famille_code, article, date_consommation = key
        qte_sum = sum(group["qte"], Decimal("0"))

        rows.append(
            {
                "famille_code": int(famille_code),
                "article": article,
                "date_consommation": date_consommation,
                "qte": qte_sum,
            }
        )

    aggregated_df = pd.DataFrame(rows, columns=["famille_code", "article", "date_consommation", "qte"])

    rows_after = int(len(aggregated_df))
    return AggregationResult(
        dataframe=aggregated_df,
        rows_before=rows_before,
        rows_after=rows_after,
        rows_aggregated=max(0, int(len(working_df) - rows_after)),
        negative_rows_ignored=negative_rows_ignored,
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
