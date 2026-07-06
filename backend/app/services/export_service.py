from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Article, ArticleRisk, Base, Commercial, Prevision
from app.repositories import article_repository
from app.services import article_service


EXPORT_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EXPORT_FORECAST_START_DATE = date(2026, 4, 29)
MODEL_SHEET_TITLE = "besoins forecasting"
MODEL_TEMPLATE_FILENAME = "model_besoins_forcasting.xlsx"
DEFAULT_MODEL_HEADERS = [
    "Lot n°",
    "ATC",
    "Famille Code",
    "ABC",
    "Désignation ",
    "UNITÉ DE MESURE OU DE COMPTE",
    "QUANTITÉ (Historique)",
    "QUANTITÉ (Forcast)",
    "PRIX UNITAIRE EN DIRHAMS (H.TVA) EN CHIFFRES",
    "TVA",
    "PRIX TOTAL EN CHIFFRES",
    "Risk Expiration (%)",
    "Risk Shortage",
    "Descriptifs Techniques",
]
MODEL_HEADERS = DEFAULT_MODEL_HEADERS
MODEL_HEADER_FILL = "FF92D050"
MODEL_HEADER_ROW_HEIGHT = 58
MODEL_COLUMN_WIDTHS = {
    "C": 12.125,
    "E": 42.9083333333333,
    "F": 16.0916666666667,
    "G": 12.9083333333333,
    "H": 13.0,
    "I": 19.2666666666667,
    "J": 14.3666666666667,
    "L": 9.90833333333333,
    "M": 13.0916666666667,
    "N": 46.0,
}
MODEL_COLUMN_NUMBER_FORMATS = {
    "G": "#,##0",
    "H": "#,##0",
    "I": "#,##0.00",
    "J": "0%",
}
SENSITIVE_COLUMN_MARKERS = ("password", "hash", "token", "secret")


def build_database_xlsx_export(db: Session) -> BytesIO:
    workbook = _load_model_workbook()
    model_sheet = workbook.active
    model_sheet.title = MODEL_SHEET_TITLE
    _write_model_sheet(db, model_sheet)
    _write_database_table_sheets(db, workbook)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


def build_database_xlsx_filename(now: datetime | None = None) -> str:
    timestamp = (now or datetime.now()).strftime("%Y%m%d_%H%M")
    return f"pharmaflow_export_{timestamp}.xlsx"


def exported_database_sheet_names() -> list[str]:
    return [
        _safe_sheet_name(table.name)
        for table in Base.metadata.sorted_tables
    ]


def _write_model_sheet(db: Session, sheet) -> None:
    headers = _read_model_headers(sheet)
    _clear_model_data_rows(sheet)
    _style_model_header_row(sheet)

    articles = _list_export_articles(db)
    article_ids = [article.id_article for article in articles]

    commercial_summaries = _get_commercial_summaries(db, article_ids)
    historical_quantities = article_repository.get_article_consumption_totals(
        db,
        article_ids,
    )
    forecast_summaries = _get_forecast_summaries(
        db,
        commercial_summaries,
    )
    risk_summaries = _get_risk_summaries(db)

    for article in articles:
        commercial_summary = commercial_summaries.get(article.id_article, {})
        forecast_summary = forecast_summaries.get(article.id_article, {})
        risk_summary = risk_summaries.get(article.id_article, {})
        row_values = _model_row_values(
            article=article,
            commercial_summary=commercial_summary,
            historical_quantity=historical_quantities.get(article.id_article, Decimal("0")),
            forecast_quantity=forecast_summary.get("quantity", Decimal("0")),
            risk_summary=risk_summary,
        )
        sheet.append([
            _excel_value_for_model_header(header, row_values)
            for header in headers
        ])

    _apply_model_column_formats(sheet)
    sheet.freeze_panes = "A2"


def _load_model_workbook():
    template_path = _resolve_model_template_path()
    if template_path is None:
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(DEFAULT_MODEL_HEADERS)
        _style_model_header_row(sheet)
        return workbook
    return load_workbook(template_path)


def _resolve_model_template_path() -> Path | None:
    service_path = Path(__file__).resolve()
    backend_template = service_path.parents[1] / "templates" / MODEL_TEMPLATE_FILENAME
    repository_template = (
        service_path.parents[3]
        / "frontend"
        / "dashboard-vue"
        / "public"
        / "templates"
        / MODEL_TEMPLATE_FILENAME
    )
    for candidate in (backend_template, repository_template):
        if candidate.exists():
            return candidate
    return None


def _read_model_headers(sheet) -> list[str]:
    headers = [str(cell.value or "").strip() for cell in sheet[1]]
    return [header for header in headers if header]


def _clear_model_data_rows(sheet) -> None:
    if sheet.max_row > 1:
        sheet.delete_rows(2, sheet.max_row - 1)


def _list_export_articles(db: Session) -> list[Article]:
    statement = select(Article).order_by(Article.id_article.asc())
    return list(db.scalars(statement))


def _get_commercial_summaries(
    db: Session,
    article_ids: list[int],
) -> dict[int, dict[str, Any]]:
    if not article_ids:
        return {}

    rows = db.execute(
        select(
            Commercial.id_article,
            Commercial.lot,
            Commercial.date_peremption,
            Commercial.prix,
        )
        .where(
            Commercial.id_article.is_not(None),
            Commercial.id_article.in_(article_ids),
        )
        .order_by(Commercial.id_article.asc(), Commercial.idarticulo.asc())
    )

    summaries: dict[int, dict[str, Any]] = defaultdict(
        lambda: {
            "lots": [],
            "latest_expiry": None,
            "prix_total": Decimal("0"),
            "prix_count": 0,
        }
    )
    for row in rows:
        article_id = int(row.id_article)
        summary = summaries[article_id]
        if row.lot and row.lot not in summary["lots"]:
            summary["lots"].append(row.lot)
        if row.date_peremption is not None:
            latest_expiry = summary["latest_expiry"]
            if latest_expiry is None or row.date_peremption > latest_expiry:
                summary["latest_expiry"] = row.date_peremption
        if row.prix is not None:
            summary["prix_total"] += Decimal(str(row.prix))
            summary["prix_count"] += 1

    return {
        article_id: {
            "lot": "; ".join(summary["lots"]),
            "latest_expiry": summary["latest_expiry"],
            "prix_moy": (
                summary["prix_total"] / Decimal(summary["prix_count"])
                if summary["prix_count"]
                else None
            ),
        }
        for article_id, summary in summaries.items()
    }


def _get_forecast_summaries(
    db: Session,
    commercial_summaries: dict[int, dict[str, Any]],
) -> dict[int, dict[str, Any]]:
    result: dict[int, dict[str, Any]] = {}
    for article_id, commercial_summary in commercial_summaries.items():
        latest_expiry = commercial_summary.get("latest_expiry")
        if latest_expiry is None:
            result[article_id] = {"quantity": Decimal("0"), "model_name": ""}
            continue

        statement = select(
            func.coalesce(func.sum(Prevision.qte_prevue), Decimal("0")).label("quantity"),
            func.max(Prevision.model_name).label("model_name"),
        ).where(
            Prevision.id_article == article_id,
            Prevision.week_end >= EXPORT_FORECAST_START_DATE,
            Prevision.week_start <= latest_expiry,
        )
        row = db.execute(statement).one()
        result[article_id] = {
            "quantity": row.quantity or Decimal("0"),
            "model_name": row.model_name or "",
        }
    return result


def _get_risk_summaries(db: Session) -> dict[int, dict[str, Any]]:
    return {
        int(row.id_article): {
            "prevision_qte": row.prevision_qte,
            "expiry_percent": row.risk_expiration_percentage,
            "shortage_level": row.shortage_level,
        }
        for row in db.scalars(select(ArticleRisk))
    }


def _model_row_values(
    *,
    article: Article,
    commercial_summary: dict[str, Any],
    historical_quantity: Decimal,
    forecast_quantity: Decimal,
    risk_summary: dict[str, Any],
) -> dict[str, Any]:
    return {
        "lot": commercial_summary.get("lot") or "",
        "atc": article.atc_code or "",
        "famille_code": article.famille_code,
        "abc": article.abc_class or "",
        "designation": article.nomenclature,
        "unite": "",
        "quantite_historique": _decimal_to_number(historical_quantity),
        "quantite_forecast": _decimal_to_number(
            risk_summary.get("prevision_qte")
            if risk_summary.get("prevision_qte") is not None
            else forecast_quantity
        ),
        "prix_unitaire": _decimal_to_number(commercial_summary.get("prix_moy")),
        "tva": "",
        "prix_total": "",
        "risk_expiration": _decimal_to_number(risk_summary.get("expiry_percent")),
        "risk_shortage": _shortage_level_export_value(risk_summary.get("shortage_level")),
        "description": article.description or "",
    }


def _excel_value_for_model_header(header: str, row_values: dict[str, Any]) -> Any:
    header_key = _normalized_model_header(header)
    header_map = {
        "lot n": "lot",
        "atc": "atc",
        "famille code": "famille_code",
        "abc": "abc",
        "designation": "designation",
        "unite de mesure ou de compte": "unite",
        "quantite historique": "quantite_historique",
        "quantite forcast": "quantite_forecast",
        "prix unitaire en dirhams htva en chiffres": "prix_unitaire",
        "tva": "tva",
        "prix total en chiffres": "prix_total",
        "risk expiration": "risk_expiration",
        "risk shortage": "risk_shortage",
        "risk shortages": "risk_shortage",
        "descriptifs techniques": "description",
    }
    value_key = header_map.get(header_key)
    return row_values.get(value_key, "") if value_key is not None else ""


def _normalized_model_header(value: str) -> str:
    normalized = value.strip().lower()
    replacements = {
        "é": "e",
        "è": "e",
        "ê": "e",
        "à": "a",
        "ù": "u",
        "ç": "c",
        "°": "",
        "%": "",
        "(": " ",
        ")": " ",
        ".": "",
        "'": "",
        "’": "",
        "-": " ",
    }
    for source, replacement in replacements.items():
        normalized = normalized.replace(source, replacement)
    normalized = " ".join(normalized.split())
    normalized = normalized.replace("h tva", "htva")
    return normalized


def _write_database_table_sheets(db: Session, workbook: Workbook) -> None:
    used_names = {workbook.worksheets[0].title}
    for table in Base.metadata.sorted_tables:
        sheet = workbook.create_sheet(
            _unique_sheet_name(_safe_sheet_name(table.name), used_names)
        )
        columns = [
            column
            for column in table.columns
            if not _is_sensitive_column(column.name)
        ]
        _write_header_row(sheet, [column.name for column in columns])

        rows = db.execute(select(*columns)).all() if columns else []
        for row in rows:
            sheet.append([
                _excel_value(value)
                for value in row
            ])

        _autosize_columns(sheet)
        sheet.freeze_panes = "A2"


def _write_header_row(sheet, headers: list[str]) -> None:
    sheet.append(headers)
    fill = PatternFill("solid", fgColor="1F4E79")
    font = Font(color="FFFFFF", bold=True)
    for cell in sheet[1]:
        cell.fill = fill
        cell.font = font


def _style_model_header_row(sheet) -> None:
    sheet.row_dimensions[1].height = MODEL_HEADER_ROW_HEIGHT
    fill = PatternFill("solid", fgColor=MODEL_HEADER_FILL)
    font = Font(name="Calibri", bold=True)
    alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for cell in sheet[1]:
        cell.fill = fill
        cell.font = font
        cell.alignment = alignment


def _apply_model_column_formats(sheet) -> None:
    for column_letter, width in MODEL_COLUMN_WIDTHS.items():
        sheet.column_dimensions[column_letter].width = width
    for column_letter, number_format in MODEL_COLUMN_NUMBER_FORMATS.items():
        for cell in sheet[column_letter]:
            cell.number_format = number_format


def _safe_sheet_name(value: str) -> str:
    invalid_chars = set("[]:*?/\\")
    cleaned = "".join("_" if char in invalid_chars else char for char in value)
    return cleaned[:31] or "table"


def _unique_sheet_name(base_name: str, used_names: set[str]) -> str:
    candidate = base_name[:31]
    index = 2
    while candidate in used_names:
        suffix = f"_{index}"
        candidate = f"{base_name[:31 - len(suffix)]}{suffix}"
        index += 1
    used_names.add(candidate)
    return candidate


def _is_sensitive_column(column_name: str) -> bool:
    lowered = column_name.lower()
    return any(marker in lowered for marker in SENSITIVE_COLUMN_MARKERS)


def _autosize_columns(sheet) -> None:
    for column_cells in sheet.columns:
        max_length = 0
        column_letter = get_column_letter(column_cells[0].column)
        for cell in column_cells:
            max_length = max(max_length, len(str(cell.value or "")))
        sheet.column_dimensions[column_letter].width = min(max(max_length + 2, 10), 48)


def _excel_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return _decimal_to_number(value)
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.replace(tzinfo=None)
    return value


def _decimal_to_number(value: Any) -> float | int | str:
    if value is None:
        return ""
    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)
        return float(value)
    return value


def _blank_if_empty_display(value: str | None) -> str:
    if value is None or value == article_service.EMPTY_DISPLAY:
        return ""
    return value


def _shortage_level_export_value(value: Any) -> str:
    labels = {
        "low": "Faible",
        "medium": "Moyen",
        "high": "Élevé",
        "Faible": "Faible",
        "Moyen": "Moyen",
        "Élevé": "Élevé",
        "Inconnu": "Inconnu",
    }
    return labels.get(str(value), "Inconnu") if value is not None else "Inconnu"
