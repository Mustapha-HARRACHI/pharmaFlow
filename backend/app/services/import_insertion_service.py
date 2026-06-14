from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

import pandas as pd
from sqlalchemy.orm import Session

from app.repositories import import_repository
from app.schemas.imports import ImportClass
from app.services.import_processing_service import to_python_date_or_none


@dataclass(frozen=True)
class InsertionResult:
    rows_received: int
    rows_inserted_or_updated: int
    rows_skipped: int
    errors: list[str] = field(default_factory=list)


def insert_articles_dataframe(
    db: Session,
    df: pd.DataFrame,
) -> InsertionResult:
    errors: list[str] = []
    rows_inserted_or_updated = 0
    rows_skipped = 0

    for row_index, row in df.iterrows():
        try:
            idarticulo = _to_int(row["idarticulo"], "idarticulo")
            stock = _to_int(row["stock"], "stock")
            prix = _to_decimal(row["prix"], "prix")
            famille_code = _to_int(row["famille_code"], "famille_code")
            depot = _to_int(row["depot"], "depot")
            dci = _to_required_str(row["dci"], "dci")
            nomenclature = _to_required_str(row["nomenclature"], "nomenclature")
            articulo = _to_required_str(row["articulo"], "articulo")

            article = import_repository.get_or_create_article(
                db,
                dci=dci,
                nomenclature=nomenclature,
                famille_code=famille_code,
            )
            import_repository.upsert_commercial(
                db,
                idarticulo=idarticulo,
                articulo=articulo,
                stock=stock,
                prix=prix,
                lot=_to_optional_str(row.get("lot")),
                date_peremption=_to_optional_date(row.get("date_peremption")),
                code_depot=depot,
                id_article=article.id_article,
            )
            rows_inserted_or_updated += 1
        except Exception as exc:
            rows_skipped += 1
            errors.append(f"Row {row_index}: {exc}")

    return InsertionResult(
        rows_received=int(len(df)),
        rows_inserted_or_updated=rows_inserted_or_updated,
        rows_skipped=rows_skipped,
        errors=errors,
    )


def insert_consommations_dataframe(
    db: Session,
    df: pd.DataFrame,
) -> InsertionResult:
    errors: list[str] = []
    rows_inserted_or_updated = 0
    rows_skipped = 0

    for row_index, row in df.iterrows():
        try:
            import_repository.upsert_consommation(
                db,
                famille_code=_to_int(row["famille_code"], "famille_code"),
                article=_to_required_str(row["article"], "article"),
                date_consommation=_to_required_date(row["date_consommation"], "date_consommation"),
                qte=_to_decimal(row["qte"], "qte"),
            )
            rows_inserted_or_updated += 1
        except Exception as exc:
            rows_skipped += 1
            errors.append(f"Row {row_index}: {exc}")

    return InsertionResult(
        rows_received=int(len(df)),
        rows_inserted_or_updated=rows_inserted_or_updated,
        rows_skipped=rows_skipped,
        errors=errors,
    )


def insert_dataframe(
    db: Session,
    df: pd.DataFrame,
    import_class: ImportClass,
) -> InsertionResult:
    if import_class == ImportClass.articles:
        return insert_articles_dataframe(db, df)

    return insert_consommations_dataframe(db, df)


def _to_int(value: object, field_name: str) -> int:
    if pd.isna(value):
        raise ValueError(f"{field_name} is required")

    try:
        numeric_value = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be an integer") from exc

    if not numeric_value.is_integer():
        raise ValueError(f"{field_name} must be an integer")

    return int(numeric_value)


def _to_decimal(value: object, field_name: str) -> Decimal:
    if pd.isna(value):
        raise ValueError(f"{field_name} is required")

    try:
        return Decimal(str(value).strip().replace(",", "."))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field_name} must be a decimal") from exc


def _to_optional_str(value: object) -> str | None:
    if pd.isna(value):
        return None

    text = str(value).strip()
    return text or None


def _to_optional_date(value: object) -> date | None:
    return to_python_date_or_none(value)


def _to_required_date(value: object, field_name: str) -> date:
    parsed_date = _to_optional_date(value)
    if parsed_date is None:
        raise ValueError(f"{field_name} is required")

    return parsed_date


def _to_required_str(value: object, field_name: str) -> str:
    text = _to_optional_str(value)
    if text is None:
        raise ValueError(f"{field_name} is required")

    return text
