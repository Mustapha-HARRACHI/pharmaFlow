from types import SimpleNamespace

import pandas as pd

from app.schemas.imports import (
    ImportAnalysisSummary,
    ImportClass,
    ImportStatus,
    ImportValidationResponse,
)
from app.services import import_service
from app.services.import_insertion_service import InsertionResult


class FakeDb:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


def _summary(import_class: ImportClass = ImportClass.articles) -> ImportAnalysisSummary:
    return ImportAnalysisSummary(
        file_name="import.xlsx",
        file_size_bytes=10,
        import_class=import_class,
        status=ImportStatus.success,
        rows_total=2,
        rows_accepted=2,
        rows_rejected=0,
        duplicates_count=1,
        empty_cells_count=3,
    )


def _patch_valid_pipeline(monkeypatch, calls: list[str], insertion_result: InsertionResult) -> None:
    monkeypatch.setattr(
        import_service.import_validation_service,
        "validate_dataframe",
        lambda df, **kwargs: ImportValidationResponse(is_valid=True, summary=_summary(kwargs["import_class"])),
    )
    monkeypatch.setattr(
        import_service.import_cleaning_service,
        "clean_dataframe",
        lambda df, import_class: calls.append("cleaning")
        or SimpleNamespace(dataframe=df, rows_after=2, rows_removed=0, removed_by_rule={}),
    )
    monkeypatch.setattr(
        import_service.import_processing_service,
        "process_dataframe",
        lambda df, import_class: calls.append("processing") or SimpleNamespace(dataframe=df),
    )
    monkeypatch.setattr(
        import_service.import_aggregation_service,
        "aggregate_dataframe",
        lambda df, import_class: calls.append("aggregation") or SimpleNamespace(dataframe=df),
    )
    monkeypatch.setattr(
        import_service.import_insertion_service,
        "insert_dataframe",
        lambda db, df, import_class: calls.append("insertion") or insertion_result,
    )
    monkeypatch.setattr(
        import_service.import_audit_service,
        "create_import_audit_log",
        lambda db, id_user, payload: calls.append("audit") or SimpleNamespace(action="audit action"),
    )


def test_invalid_dataframe_stops_before_pipeline_and_does_not_commit(monkeypatch) -> None:
    calls: list[str] = []
    db = FakeDb()
    invalid_summary = _summary()
    invalid_summary.status = ImportStatus.failed

    monkeypatch.setattr(
        import_service.import_validation_service,
        "validate_dataframe",
        lambda *_args, **_kwargs: ImportValidationResponse(is_valid=False, summary=invalid_summary),
    )
    monkeypatch.setattr(import_service.import_cleaning_service, "clean_dataframe", lambda *_args: calls.append("cleaning"))

    response = import_service.run_import_pipeline_from_dataframe(
        db,
        pd.DataFrame(),
        import_class=ImportClass.articles,
        file_name="invalid.xlsx",
    )

    assert response.success is False
    assert calls == []
    assert db.commits == 0
    assert db.rollbacks == 0


def test_valid_articles_dataframe_runs_full_pipeline_and_commits(monkeypatch) -> None:
    calls: list[str] = []
    db = FakeDb()
    _patch_valid_pipeline(monkeypatch, calls, InsertionResult(2, 2, 0))

    response = import_service.run_import_pipeline_from_dataframe(
        db,
        pd.DataFrame({"Id Articulo": [1, 2]}),
        import_class=ImportClass.articles,
        file_name="articles.xlsx",
    )

    assert calls == ["cleaning", "processing", "aggregation", "insertion", "audit"]
    assert db.commits == 1
    assert response.success is True
    assert response.summary.message == "Import terminé avec succès."


def test_valid_consommations_dataframe_runs_full_pipeline_and_succeeds(monkeypatch) -> None:
    calls: list[str] = []
    db = FakeDb()
    _patch_valid_pipeline(monkeypatch, calls, InsertionResult(2, 2, 0))

    response = import_service.run_import_pipeline_from_dataframe(
        db,
        pd.DataFrame({"Article": ["A", "B"]}),
        import_class=ImportClass.consommations,
        file_name="consommations.xlsx",
    )

    assert calls == ["cleaning", "processing", "aggregation", "insertion", "audit"]
    assert response.success is True
    assert response.summary.import_class == ImportClass.consommations


def test_insertion_skipped_rows_return_warning_and_update_rejected_count(monkeypatch) -> None:
    calls: list[str] = []
    db = FakeDb()
    _patch_valid_pipeline(monkeypatch, calls, InsertionResult(2, 1, 1, ["Row 1: erreur"]))
    monkeypatch.setattr(
        import_service.import_cleaning_service,
        "clean_dataframe",
        lambda df, import_class: calls.append("cleaning")
        or SimpleNamespace(dataframe=df, rows_after=2, rows_removed=1, removed_by_rule={}),
    )

    response = import_service.run_import_pipeline_from_dataframe(
        db,
        pd.DataFrame({"Id Articulo": [1, 2, 3]}),
        import_class=ImportClass.articles,
        file_name="articles.xlsx",
    )

    assert response.success is True
    assert response.summary.message == "Import terminé avec avertissements."
    assert response.summary.rows_rejected == 2


def test_zero_inserted_rows_returns_failure_message(monkeypatch) -> None:
    calls: list[str] = []
    db = FakeDb()
    _patch_valid_pipeline(monkeypatch, calls, InsertionResult(2, 0, 2, ["Row 1: erreur", "Row 2: erreur"]))

    response = import_service.run_import_pipeline_from_dataframe(
        db,
        pd.DataFrame({"Id Articulo": [1, 2]}),
        import_class=ImportClass.articles,
        file_name="articles.xlsx",
    )

    assert response.success is False
    assert response.summary.status == ImportStatus.failed
    assert response.summary.message == "Import échoué. Aucune ligne n'a été insérée ou mise à jour."


def test_fatal_exception_during_audit_rolls_back(monkeypatch) -> None:
    calls: list[str] = []
    db = FakeDb()
    _patch_valid_pipeline(monkeypatch, calls, InsertionResult(2, 2, 0))

    def raise_audit_error(*_args, **_kwargs):
        raise RuntimeError("audit boom")

    monkeypatch.setattr(import_service.import_audit_service, "create_import_audit_log", raise_audit_error)

    response = import_service.run_import_pipeline_from_dataframe(
        db,
        pd.DataFrame({"Id Articulo": [1, 2]}),
        import_class=ImportClass.articles,
        file_name="articles.xlsx",
    )

    assert response.success is False
    assert db.rollbacks == 1
    assert db.commits == 0
    assert "audit boom" in response.summary.message


def test_run_import_pipeline_from_path_rejects_non_xlsx_extension() -> None:
    db = FakeDb()

    response = import_service.run_import_pipeline_from_path(
        db,
        "import.csv",
        import_class=ImportClass.articles,
    )

    assert response.success is False
    assert response.summary.message == "Format invalide. Seuls les fichiers .xlsx sont acceptés."
    assert db.commits == 0


def test_consommations_pipeline_aggregation_remains_unchanged(monkeypatch) -> None:
    db = FakeDb()
    inserted_frames: list[pd.DataFrame] = []

    monkeypatch.setattr(
        import_service.import_validation_service,
        "validate_dataframe",
        lambda df, **kwargs: ImportValidationResponse(
            is_valid=True,
            summary=ImportAnalysisSummary(
                file_name="consommations.xlsx",
                file_size_bytes=10,
                import_class=kwargs["import_class"],
                status=ImportStatus.success,
                rows_total=2,
            ),
        ),
    )

    def capture_inserted_dataframe(_db, df, import_class):
        inserted_frames.append(df.copy())
        return InsertionResult(rows_received=len(df), rows_inserted_or_updated=len(df), rows_skipped=0)

    monkeypatch.setattr(import_service.import_insertion_service, "insert_dataframe", capture_inserted_dataframe)
    monkeypatch.setattr(
        import_service.import_audit_service,
        "create_import_audit_log",
        lambda db, id_user, payload: SimpleNamespace(action="audit action"),
    )

    response = import_service.run_import_pipeline_from_dataframe(
        db,
        pd.DataFrame(
            [
                {"Article": "PARACETAMOL CP 500MG", "Date Consommation": "2026-04-21", "Qte": 10},
                {"Article": "PARACETAMOL CP 500MG", "Date Consommation": "2026-04-21", "Qte": 5},
            ]
        ),
        import_class=ImportClass.consommations,
        file_name="consommations.xlsx",
    )

    assert response.success is True
    assert len(inserted_frames) == 1
    assert len(inserted_frames[0]) == 1
    assert inserted_frames[0].iloc[0]["qte"] == 15
