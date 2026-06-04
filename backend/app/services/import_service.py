from __future__ import annotations

from pathlib import Path

import pandas as pd
from sqlalchemy.orm import Session

from app.schemas.imports import (
    ImportAnalysisSummary,
    ImportClass,
    ImportErrorItem,
    ImportExecutionResponse,
    ImportStatus,
)
from app.services import (
    import_aggregation_service,
    import_audit_service,
    import_cleaning_service,
    import_insertion_service,
    import_processing_service,
    import_validation_service,
)


SUCCESS_MESSAGE = "Import terminé avec succès."
WARNING_MESSAGE = "Import terminé avec avertissements."
FAILED_NO_ROWS_MESSAGE = "Import échoué. Aucune ligne n'a été insérée ou mise à jour."
INVALID_FORMAT_MESSAGE = "Format invalide. Seuls les fichiers .xlsx sont acceptés."
UNREADABLE_FILE_MESSAGE = "Impossible de lire le fichier Excel."


def run_import_pipeline_from_dataframe(
    db: Session,
    df: pd.DataFrame,
    *,
    import_class: ImportClass,
    file_name: str,
    file_size_bytes: int = 0,
    id_user: int | None = 1,
) -> ImportExecutionResponse:
    validation_response = import_validation_service.validate_dataframe(
        df,
        file_name=file_name,
        file_size_bytes=file_size_bytes,
        import_class=import_class,
    )
    summary = validation_response.summary

    if not validation_response.is_valid:
        return ImportExecutionResponse(success=False, summary=summary)

    try:
        cleaning_result = import_cleaning_service.clean_dataframe(df, import_class)
        processing_result = import_processing_service.process_dataframe(cleaning_result.dataframe, import_class)
        aggregation_result = import_aggregation_service.aggregate_dataframe(processing_result.dataframe, import_class)
        insertion_result = import_insertion_service.insert_dataframe(db, aggregation_result.dataframe, import_class)

        success = insertion_result.rows_inserted_or_updated > 0
        summary.rows_accepted = cleaning_result.rows_after
        summary.rows_rejected = cleaning_result.rows_removed + insertion_result.rows_skipped
        summary.errors = [ImportErrorItem(message=error) for error in insertion_result.errors]
        summary.status = ImportStatus.success if success else ImportStatus.failed
        summary.message = _get_completion_message(success, insertion_result.rows_skipped)

        audit_payload = import_audit_service.build_audit_payload_from_results(
            import_class=import_class,
            file_name=file_name,
            file_size_bytes=file_size_bytes,
            rows_total=summary.rows_total,
            rows_accepted=summary.rows_accepted,
            rows_rejected=summary.rows_rejected,
            duplicates_count=summary.duplicates_count,
            empty_cells_count=summary.empty_cells_count,
            rows_inserted_or_updated=insertion_result.rows_inserted_or_updated,
            rows_skipped=insertion_result.rows_skipped,
            errors=insertion_result.errors,
            status=summary.status.value,
        )
        audit_log = import_audit_service.create_import_audit_log(db, id_user=id_user, payload=audit_payload)
        db.commit()

        return ImportExecutionResponse(
            success=success,
            summary=summary,
            audit_action=getattr(audit_log, "action", None),
        )
    except Exception as exc:
        db.rollback()
        summary.status = ImportStatus.failed
        summary.message = str(exc)
        summary.errors = [*summary.errors, ImportErrorItem(message=str(exc))]
        return ImportExecutionResponse(success=False, summary=summary)


def run_import_pipeline_from_path(
    db: Session,
    file_path: str | Path,
    *,
    import_class: ImportClass,
    id_user: int | None = 1,
) -> ImportExecutionResponse:
    path = Path(file_path)
    file_size_bytes = path.stat().st_size if path.exists() else 0

    if not import_validation_service.is_xlsx_file(path.name):
        return _build_failed_execution_response(
            import_class=import_class,
            file_name=path.name,
            file_size_bytes=file_size_bytes,
            message=INVALID_FORMAT_MESSAGE,
        )

    try:
        df = pd.read_excel(path)
    except Exception:
        return _build_failed_execution_response(
            import_class=import_class,
            file_name=path.name,
            file_size_bytes=file_size_bytes,
            message=UNREADABLE_FILE_MESSAGE,
        )

    return run_import_pipeline_from_dataframe(
        db,
        df,
        import_class=import_class,
        file_name=path.name,
        file_size_bytes=file_size_bytes,
        id_user=id_user,
    )


def _get_completion_message(success: bool, rows_skipped: int) -> str:
    if not success:
        return FAILED_NO_ROWS_MESSAGE
    if rows_skipped > 0:
        return WARNING_MESSAGE

    return SUCCESS_MESSAGE


def _build_failed_execution_response(
    *,
    import_class: ImportClass,
    file_name: str,
    file_size_bytes: int,
    message: str,
) -> ImportExecutionResponse:
    summary = ImportAnalysisSummary(
        file_name=file_name,
        file_size_bytes=file_size_bytes,
        import_class=import_class,
        status=ImportStatus.failed,
        rows_total=0,
        rows_accepted=0,
        rows_rejected=0,
        errors=[ImportErrorItem(message=message)],
        message=message,
    )
    return ImportExecutionResponse(success=False, summary=summary)
