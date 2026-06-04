from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.repositories import import_repository
from app.schemas.imports import ImportClass


@dataclass(frozen=True)
class ImportAuditPayload:
    import_class: ImportClass
    file_name: str
    file_size_bytes: int = 0
    rows_total: int = 0
    rows_accepted: int = 0
    rows_rejected: int = 0
    duplicates_count: int = 0
    empty_cells_count: int = 0
    rows_inserted_or_updated: int = 0
    rows_skipped: int = 0
    status: str = "success"
    error_report: list[str] = field(default_factory=list)


def format_import_class_label(import_class: ImportClass) -> str:
    if import_class == ImportClass.articles:
        return "Articles"

    return "Consommations"


def build_error_report_text(errors: list[str], max_errors: int = 5) -> str:
    if not errors:
        return "none"

    visible_errors = errors[:max_errors]
    error_report = " ; ".join(visible_errors)
    remaining_count = len(errors) - len(visible_errors)
    if remaining_count > 0:
        error_report = f"{error_report} ; ... (+{remaining_count} autres erreurs)"

    return error_report


def build_import_audit_action(payload: ImportAuditPayload) -> str:
    return " | ".join(
        [
            f"Importation {format_import_class_label(payload.import_class)}",
            f"file_name={payload.file_name}",
            f"file_size={payload.file_size_bytes}",
            f"rows_total={payload.rows_total}",
            f"rows_accepted={payload.rows_accepted}",
            f"rows_rejected={payload.rows_rejected}",
            f"duplicates_count={payload.duplicates_count}",
            f"empty_cells_count={payload.empty_cells_count}",
            f"rows_inserted_or_updated={payload.rows_inserted_or_updated}",
            f"rows_skipped={payload.rows_skipped}",
            f"status={payload.status}",
            f"error_report={build_error_report_text(payload.error_report)}",
        ]
    )


def create_import_audit_log(
    db: Session,
    *,
    id_user: int | None,
    payload: ImportAuditPayload,
) -> AuditLog:
    action = build_import_audit_action(payload)
    return import_repository.create_audit_log(db, id_user=id_user, action=action)


def build_audit_payload_from_results(
    *,
    import_class: ImportClass,
    file_name: str,
    file_size_bytes: int,
    rows_total: int,
    rows_accepted: int,
    rows_rejected: int,
    duplicates_count: int,
    empty_cells_count: int,
    rows_inserted_or_updated: int,
    rows_skipped: int,
    errors: list[str],
    status: str,
) -> ImportAuditPayload:
    return ImportAuditPayload(
        import_class=import_class,
        file_name=file_name,
        file_size_bytes=file_size_bytes,
        rows_total=rows_total,
        rows_accepted=rows_accepted,
        rows_rejected=rows_rejected,
        duplicates_count=duplicates_count,
        empty_cells_count=empty_cells_count,
        rows_inserted_or_updated=rows_inserted_or_updated,
        rows_skipped=rows_skipped,
        status=status,
        error_report=errors,
    )
