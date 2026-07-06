from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from sqlalchemy.orm import Session

from app.repositories import article_repository
from app.schemas.imports import (
    ImportAnalysisSummary,
    ImportClass,
    ImportErrorItem,
    ImportExecutionResponse,
    ImportStatus,
)
from app.services import (
    article_classification_service,
    coverage_service,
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
CONSUMMATIONS_REQUIRE_ARTICLES_MESSAGE = (
    "Importation impossible : veuillez d’abord importer la classe Articles."
)
ARTICLE_CLEANING_REJECTION_MESSAGES = {
    "invalid_depot": "Lignes rejetées par dépôt non autorisé",
    "invalid_famille_code": "Lignes rejetées par famille non autorisée",
    "invalid_stock": "Lignes rejetées par stock < 0 ou invalide",
    "invalid_prix": "Lignes rejetées par prix <= 0 ou invalide",
    "prix_null_or_empty": "Lignes rejetées par prix vide ou absent",
    "prix_zero_or_negative": "Lignes rejetées par prix nul ou négatif",
    "prix_positive_but_suspiciously_low": "Lignes acceptées avec prix positif suspect (< 0,1)",
    "invalid_date_peremption": "Lignes rejetées par date de péremption expirée",
    "duplicate_idarticulo": "Doublons idarticulo ignorés en gardant la dernière occurrence",
}
CONSOMMATION_CLEANING_REJECTION_MESSAGES = {
    "invalid_famille_code": "Lignes rejetées par Famille Code absent ou invalide",
    "missing_article": "Lignes rejetées par Article absent",
    "invalid_qte": "Lignes rejetées par Qte absente ou invalide",
    "negative_qte": "Lignes ignorées car Qte négative",
    "invalid_date_consommation": "Lignes rejetées par Date Consommation absente ou invalide",
}


@dataclass(frozen=True)
class ArticleMatchingResult:
    dataframe: pd.DataFrame
    referenced_articles_count: int = 0
    recognized_articles_count: int = 0
    unrecognized_articles_count: int = 0
    unmatched_rows_count: int = 0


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
        matching_result = _filter_consumptions_by_existing_articles(
            db,
            import_class,
            aggregation_result.dataframe,
        )
        insertion_result = import_insertion_service.insert_dataframe(db, matching_result.dataframe, import_class)

        success = insertion_result.rows_inserted_or_updated > 0
        cleaning_errors = _build_cleaning_diagnostic_errors(import_class, cleaning_result)
        article_matching_errors = _build_article_matching_diagnostic_errors(import_class, matching_result)
        aggregation_errors = _build_aggregation_diagnostic_errors(import_class, aggregation_result)
        aggregation_negative_rows_ignored = getattr(aggregation_result, "negative_rows_ignored", 0)
        has_rejection_warnings = _has_rejection_warnings(
            import_class=import_class,
            cleaning_result=cleaning_result,
            aggregation_negative_rows_ignored=aggregation_negative_rows_ignored,
            insertion_result=insertion_result,
        )
        summary.rows_accepted = insertion_result.rows_inserted_or_updated
        summary.rows_rejected = (
            cleaning_result.rows_removed
            + aggregation_negative_rows_ignored
            + insertion_result.rows_skipped
        )
        summary.rows_inserted_or_updated = insertion_result.rows_inserted_or_updated
        summary.rows_skipped = insertion_result.rows_skipped
        summary.rows_ignored = aggregation_negative_rows_ignored
        summary.referenced_articles_count = matching_result.referenced_articles_count
        summary.recognized_articles_count = matching_result.recognized_articles_count
        summary.unrecognized_articles_count = matching_result.unrecognized_articles_count
        summary.errors = [
            *cleaning_errors,
            *article_matching_errors,
            *aggregation_errors,
            *_build_insertion_diagnostic_errors(import_class, insertion_result),
        ]
        summary.status = ImportStatus.success if success else ImportStatus.failed
        summary.message = _get_completion_message(success, has_rejection_warnings)
        if success:
            if import_class == ImportClass.articles:
                article_classification_service.enrich_unclassified_articles(db)
            elif import_class == ImportClass.consommations:
                article_classification_service.recalculate_abc_classes(db)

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

        if success and import_class == ImportClass.consommations:
            try:
                coverage_service.request_coverage_background_run(db)
            except Exception:
                db.rollback()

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


def _has_rejection_warnings(
    *,
    import_class: ImportClass,
    cleaning_result: import_cleaning_service.CleaningResult,
    aggregation_negative_rows_ignored: int,
    insertion_result: import_insertion_service.InsertionResult,
) -> bool:
    if import_class == ImportClass.consommations:
        return (
            cleaning_result.rows_removed > 0
            or aggregation_negative_rows_ignored > 0
            or insertion_result.rows_skipped > 0
        )

    return insertion_result.rows_skipped > 0


def _get_completion_message(success: bool, has_rejection_warnings: bool) -> str:
    if not success:
        return FAILED_NO_ROWS_MESSAGE
    if has_rejection_warnings:
        return WARNING_MESSAGE

    return SUCCESS_MESSAGE


def _build_cleaning_diagnostic_errors(
    import_class: ImportClass,
    cleaning_result: import_cleaning_service.CleaningResult,
) -> list[ImportErrorItem]:
    if import_class == ImportClass.consommations:
        return [
            ImportErrorItem(message=f"{message} : {count}")
            for rule, message in CONSOMMATION_CLEANING_REJECTION_MESSAGES.items()
            if (count := cleaning_result.removed_by_rule.get(rule, 0)) > 0
        ]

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


def _filter_consumptions_by_existing_articles(
    db: Session,
    import_class: ImportClass,
    df: pd.DataFrame,
) -> ArticleMatchingResult:
    if import_class != ImportClass.consommations:
        return ArticleMatchingResult(dataframe=df)
    if not {"famille_code", "article"}.issubset(df.columns):
        return ArticleMatchingResult(dataframe=df)

    identities = {
        (int(row["famille_code"]), str(row["article"]).strip())
        for _, row in df[["famille_code", "article"]].dropna().iterrows()
        if str(row["article"]).strip()
    }
    matched_identities = article_repository.get_existing_article_identities(db, identities)
    if not identities:
        return ArticleMatchingResult(dataframe=df)

    matched_mask = df.apply(
        lambda row: (
            int(row["famille_code"]),
            str(row["article"]).strip(),
        ) in matched_identities,
        axis=1,
    )

    return ArticleMatchingResult(
        dataframe=df,
        referenced_articles_count=len(identities),
        recognized_articles_count=len(matched_identities),
        unrecognized_articles_count=len(identities - matched_identities),
        unmatched_rows_count=int((~matched_mask).sum()),
    )


def _build_article_matching_diagnostic_errors(
    import_class: ImportClass,
    matching_result: ArticleMatchingResult,
) -> list[ImportErrorItem]:
    if import_class != ImportClass.consommations:
        return []

    diagnostics = [
        ImportErrorItem(
            message=f"Articles uniques après traitement : {matching_result.referenced_articles_count}"
        ),
        ImportErrorItem(
            message=f"Articles reconnus dans le référentiel : {matching_result.recognized_articles_count}"
        ),
        ImportErrorItem(
            message=f"Articles non reconnus dans le référentiel : {matching_result.unrecognized_articles_count}"
        ),
    ]
    return diagnostics


def _build_aggregation_diagnostic_errors(
    import_class: ImportClass,
    aggregation_result: import_aggregation_service.AggregationResult,
) -> list[ImportErrorItem]:
    if import_class != ImportClass.consommations:
        return []

    diagnostics: list[ImportErrorItem] = []
    rows_aggregated = getattr(aggregation_result, "rows_aggregated", 0)
    negative_rows_ignored = getattr(aggregation_result, "negative_rows_ignored", 0)
    if negative_rows_ignored > 0:
        diagnostics.append(
            ImportErrorItem(
                message=f"Lignes ignorées car Qte négative : {negative_rows_ignored}"
            )
        )
    if rows_aggregated > 0:
        diagnostics.append(
            ImportErrorItem(
                message=f"Lignes agrégées après traitement des doublons : {rows_aggregated}"
            )
        )

    return diagnostics


def _build_insertion_diagnostic_errors(
    import_class: ImportClass,
    insertion_result: import_insertion_service.InsertionResult,
) -> list[ImportErrorItem]:
    if import_class == ImportClass.consommations:
        if insertion_result.rows_skipped <= 0:
            return []
        return [
            ImportErrorItem(
                message=f"Lignes rejetées pendant l'insertion des consommations : {insertion_result.rows_skipped}"
            )
        ]

    return [ImportErrorItem(message=error) for error in insertion_result.errors]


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


def has_articles_for_consumption_import(db: Session) -> bool:
    return article_repository.count_articles(db) > 0
