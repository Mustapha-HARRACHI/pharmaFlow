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
ARTICLE_CLEANING_REJECTION_MESSAGES = {
    "invalid_depot": "Lignes rejetées par dépôt non autorisé",
    "invalid_famille_code": "Lignes rejetées par famille non autorisée",
    "invalid_stock": "Lignes rejetées par stock <= 0 ou invalide",
    "invalid_prix": "Lignes rejetées par prix <= 0 ou invalide",
    "prix_null_or_empty": "Lignes rejetées par prix vide ou absent",
    "prix_zero_or_negative": "Lignes rejetées par prix nul ou négatif",
    "prix_positive_but_suspiciously_low": "Lignes acceptées avec prix positif suspect (< 0,1)",
    "invalid_date_peremption": "Lignes rejetées par date de péremption expirée",
    "duplicate_idarticulo": "Doublons idarticulo ignorés en gardant la dernière occurrence",
}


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
        cleaning_errors = _build_cleaning_diagnostic_errors(import_class, cleaning_result)
        summary.rows_accepted = cleaning_result.rows_after
        summary.rows_rejected = cleaning_result.rows_removed + insertion_result.rows_skipped
        summary.errors = [
            *cleaning_errors,
            *[ImportErrorItem(message=error) for error in insertion_result.errors],
        ]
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
            errors=[error.message for error in summary.errors],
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


def _build_cleaning_diagnostic_errors(
    import_class: ImportClass,
    cleaning_result: import_cleaning_service.CleaningResult,
) -> list[ImportErrorItem]:
    if import_class != ImportClass.articles:
        return []

    diagnostics = [
        ImportErrorItem(message=f"{message}: {count}")
        for rule, message in ARTICLE_CLEANING_REJECTION_MESSAGES.items()
        if (count := cleaning_result.removed_by_rule.get(rule, 0)) > 0
    ]

    rule_rejection_count = sum(cleaning_result.removed_by_rule.values())
    if rule_rejection_count > cleaning_result.rows_removed:
        diagnostics.append(
            ImportErrorItem(
                message=(
                    "Les compteurs par règle sont diagnostiques et non exclusifs: "
                    "une même ligne peut être signalée pour plusieurs raisons."
                )
            )
        )

    return diagnostics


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
