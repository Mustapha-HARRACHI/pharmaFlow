from types import SimpleNamespace
from decimal import Decimal

import pandas as pd
import pytest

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

    def scalar(self, _statement):
        return 1

    def execute(self, _statement):
        return []


@pytest.fixture(autouse=True)
def default_article_reference(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(import_service.article_repository, "count_articles", lambda _db: 1)
    monkeypatch.setattr(
        import_service.article_repository,
        "get_existing_article_identities",
        lambda _db, identities: set(identities),
    )
    monkeypatch.setattr(
        import_service.article_classification_service,
        "enrich_unclassified_articles",
        lambda _db: 0,
    )
    monkeypatch.setattr(
        import_service.article_classification_service,
        "recalculate_abc_classes",
        lambda _db: 0,
    )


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
        import_service.article_classification_service,
        "enrich_unclassified_articles",
        lambda _db: calls.append("classification") or 1,
    )
    monkeypatch.setattr(
        import_service.article_classification_service,
        "recalculate_abc_classes",
        lambda _db: calls.append("classification") or 1,
    )
    monkeypatch.setattr(import_service.article_repository, "count_articles", lambda _db: 1)
    monkeypatch.setattr(
        import_service.article_repository,
        "get_existing_article_identities",
        lambda _db, identities: set(identities),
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

    assert calls == ["cleaning", "processing", "aggregation", "insertion", "classification", "audit"]
    assert db.commits == 1
    assert response.success is True
    assert response.summary.message == "Import terminé avec succès."


def test_valid_consommations_dataframe_runs_full_pipeline_and_succeeds(monkeypatch) -> None:
    calls: list[str] = []
    db = FakeDb()
    _patch_valid_pipeline(monkeypatch, calls, InsertionResult(2, 2, 0))

    response = import_service.run_import_pipeline_from_dataframe(
        db,
            pd.DataFrame(
                {
                    "Famille Code": [900, 901],
                    "Date Consommation": ["2026-04-21", "2026-04-22"],
                    "Article": ["A", "B"],
                    "Qte": [1, 2],
                }
            ),
        import_class=ImportClass.consommations,
        file_name="consommations.xlsx",
    )

    assert calls == ["cleaning", "processing", "aggregation", "insertion", "classification", "audit"]
    assert response.success is True
    assert response.summary.import_class == ImportClass.consommations
    assert response.summary.rows_inserted_or_updated == 2
    assert response.summary.rows_rejected == 0


def test_consommations_pipeline_keeps_existing_insertion_rules_when_allowed(monkeypatch) -> None:
    calls: list[str] = []
    db = FakeDb()
    _patch_valid_pipeline(monkeypatch, calls, InsertionResult(2, 2, 0))

    response = import_service.run_import_pipeline_from_dataframe(
        db,
        pd.DataFrame(
            {
                "Famille Code": [900],
                "Date Consommation": ["2026-04-21"],
                "Article": ["A"],
                "Qte": [1],
            }
        ),
        import_class=ImportClass.consommations,
        file_name="consommations.xlsx",
    )

    assert response.success is True
    assert response.summary.status == ImportStatus.success
    assert response.summary.rows_inserted_or_updated == 2
    assert response.summary.rows_rejected == 0
    assert calls == ["cleaning", "processing", "aggregation", "insertion", "classification", "audit"]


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
                    {
                        "Famille Code": 900,
                        "Date Consommation": "2026-04-21",
                        "Article": "PARACETAMOL CP 500MG",
                        "Qte": 10,
                    },
                    {
                        "Famille Code": 900,
                        "Date Consommation": "2026-04-21",
                        "Article": "PARACETAMOL CP 500MG",
                        "Qte": 5,
                    },
                ]
            ),
        import_class=ImportClass.consommations,
        file_name="consommations.xlsx",
    )

    assert response.success is True
    assert len(inserted_frames) == 1
    assert len(inserted_frames[0]) == 1
    assert inserted_frames[0].iloc[0]["qte"] == 15


def test_consommations_pipeline_returns_french_summary_counters(monkeypatch) -> None:
    db = FakeDb()
    inserted_frames: list[pd.DataFrame] = []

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
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-21",
                    "Article": "HALDOL 30MG/15ML GTTES BUV (HALOPERIDOL)",
                    "Qte": "10",
                },
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-21",
                    "Article": "HALDOL 30MG/15ML GTTES BUV (HALOPERIDOL)",
                    "Qte": "-3",
                },
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-22",
                    "Article": "MOPRAL 20MG GELULE (OMEPRAZOLE)",
                    "Qte": "5",
                },
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-22",
                    "Article": "MOPRAL 20MG GELULE (OMEPRAZOLE)",
                    "Qte": "-8",
                },
                {
                    "Famille Code": "",
                    "Date Consommation": "2026-04-23",
                    "Article": "ZOVIRAX 250MG",
                    "Qte": "1,5",
                },
            ]
        ),
        import_class=ImportClass.consommations,
        file_name="consommations.xlsx",
    )

    messages = [error.message for error in response.summary.errors]

    assert response.success is True
    assert response.summary.rows_accepted == 2
    assert response.summary.rows_rejected == 3
    assert "Lignes rejetées par Famille Code absent ou invalide : 1" in messages
    assert "Lignes ignorées car Qte négative : 2" in messages
    assert not any("Groupes rejetés par retour supérieur" in message for message in messages)
    assert not any("Retours traités avec succès" in message for message in messages)
    assert not any("Row " in message or "integer" in message for message in messages)
    assert inserted_frames[0].iloc[0]["article"] == "HALOPERIDOL GOUTTES BUV 30MG/15ML"
    assert inserted_frames[0].iloc[0]["qte"] == Decimal("10")
    assert inserted_frames[0].iloc[1]["qte"] == Decimal("5")


def test_consommations_message_success_with_duplicate_aggregation_only(monkeypatch) -> None:
    db = FakeDb()

    def capture_inserted_dataframe(_db, df, import_class):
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
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-21",
                    "Article": "MOPRAL 20MG GELULE (OMEPRAZOLE)",
                    "Qte": 10,
                },
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-21",
                    "Article": "MOPRAL 20MG GELULE (OMEPRAZOLE)",
                    "Qte": 5,
                },
            ]
        ),
        import_class=ImportClass.consommations,
        file_name="consommations.xlsx",
    )

    assert response.success is True
    assert response.summary.message == "Import terminé avec succès."


def test_consommations_message_warning_with_cleaning_rejection(monkeypatch) -> None:
    db = FakeDb()

    def capture_inserted_dataframe(_db, df, import_class):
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
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-21",
                    "Article": "MOPRAL 20MG GELULE (OMEPRAZOLE)",
                    "Qte": 10,
                },
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-22",
                    "Article": "MOPRAL 20MG GELULE (OMEPRAZOLE)",
                    "Qte": "bad",
                },
            ]
        ),
        import_class=ImportClass.consommations,
        file_name="consommations.xlsx",
    )

    assert response.success is True
    assert response.summary.message == "Import terminé avec avertissements."


def test_consommations_message_warning_when_negative_qte_is_ignored(monkeypatch) -> None:
    db = FakeDb()

    def capture_inserted_dataframe(_db, df, import_class):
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
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-21",
                    "Article": "MOPRAL 20MG GELULE (OMEPRAZOLE)",
                    "Qte": 10,
                },
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-22",
                    "Article": "ARTICLE RETOUR TEST",
                    "Qte": 1,
                },
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-22",
                    "Article": "ARTICLE RETOUR TEST",
                    "Qte": -3,
                },
            ]
        ),
        import_class=ImportClass.consommations,
        file_name="consommations.xlsx",
    )

    assert response.success is True
    assert response.summary.message == "Import terminé avec avertissements."


def test_consommations_message_warning_when_negative_row_is_ignored_from_duplicate_group(monkeypatch) -> None:
    db = FakeDb()

    def capture_inserted_dataframe(_db, df, import_class):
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
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-21",
                    "Article": "MOPRAL 20MG GELULE (OMEPRAZOLE)",
                    "Qte": 10,
                },
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-21",
                    "Article": "MOPRAL 20MG GELULE (OMEPRAZOLE)",
                    "Qte": -3,
                },
            ]
        ),
        import_class=ImportClass.consommations,
        file_name="consommations.xlsx",
    )

    messages = [error.message for error in response.summary.errors]

    assert response.success is True
    assert response.summary.message == "Import terminé avec avertissements."
    assert "Lignes ignorées car Qte négative : 1" in messages
    assert not any("Retours traités avec succès" in message for message in messages)


def test_consommations_message_failure_when_no_rows_inserted(monkeypatch) -> None:
    db = FakeDb()

    def capture_inserted_dataframe(_db, df, import_class):
        return InsertionResult(rows_received=len(df), rows_inserted_or_updated=0, rows_skipped=0)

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
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-21",
                    "Article": "ARTICLE RETOUR TEST",
                    "Qte": -2,
                },
            ]
        ),
        import_class=ImportClass.consommations,
        file_name="consommations.xlsx",
    )

    assert response.success is False
    assert response.summary.message == "Import échoué. Aucune ligne n'a été insérée ou mise à jour."
    assert "Lignes ignorées car Qte négative : 1" in [error.message for error in response.summary.errors]


def test_consommations_article_matching_stats_are_summarized_and_non_blocking(monkeypatch) -> None:
    db = FakeDb()
    inserted_articles: list[str] = []

    def capture_inserted_dataframe(_db, df, import_class):
        inserted_articles.extend(df["article"].tolist())
        return InsertionResult(rows_received=len(df), rows_inserted_or_updated=len(df), rows_skipped=0)

    def fake_existing_article_identities(_db, identities):
        assert identities == {
            (900, "OMEPRAZOLE GELULE 20MG"),
            (900, "HALOPERIDOL GOUTTES BUV 30MG/15ML"),
            (901, "NYLON_2/0_CT 3/8 24MM_75CM"),
        }
        return {
            (900, "OMEPRAZOLE GELULE 20MG"),
            (901, "NYLON_2/0_CT 3/8 24MM_75CM"),
        }

    monkeypatch.setattr(import_service.import_insertion_service, "insert_dataframe", capture_inserted_dataframe)
    monkeypatch.setattr(
        import_service.article_repository,
        "get_existing_article_identities",
        fake_existing_article_identities,
    )
    monkeypatch.setattr(
        import_service.import_audit_service,
        "create_import_audit_log",
        lambda db, id_user, payload: SimpleNamespace(action="audit action"),
    )

    response = import_service.run_import_pipeline_from_dataframe(
        db,
        pd.DataFrame(
            [
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-21",
                    "Article": "MOPRAL 20MG GELULE (OMEPRAZOLE)",
                    "Qte": 10,
                },
                {
                    "Famille Code": 900,
                    "Date Consommation": "2026-04-22",
                    "Article": "HALDOL 30MG/15ML GTTES BUV (HALOPERIDOL)",
                    "Qte": 5,
                },
                {
                    "Famille Code": 901,
                    "Date Consommation": "2026-04-23",
                    "Article": "NYLON_2/0_CT 3/8 24MM_75CM",
                    "Qte": 2,
                },
            ]
        ),
        import_class=ImportClass.consommations,
        file_name="consommations.xlsx",
    )

    messages = [error.message for error in response.summary.errors]

    assert response.success is True
    assert response.summary.message == "Import terminé avec succès."
    assert response.summary.rows_inserted_or_updated == 3
    assert response.summary.rows_rejected == 0
    assert response.summary.referenced_articles_count == 3
    assert response.summary.recognized_articles_count == 2
    assert response.summary.unrecognized_articles_count == 1
    assert set(inserted_articles) == {
        "OMEPRAZOLE GELULE 20MG",
        "HALOPERIDOL GOUTTES BUV 30MG/15ML",
        "NYLON_2/0_CT 3/8 24MM_75CM",
    }
    assert "Articles uniques après traitement : 3" in messages
    assert "Articles reconnus dans le référentiel : 2" in messages
    assert "Articles non reconnus dans le référentiel : 1" in messages
    assert "Lignes rejetées car article introuvable : 1" not in messages


def test_articles_pipeline_uses_safer_nomenclature_for_article_identity(monkeypatch) -> None:
    db = FakeDb()
    identities: dict[tuple[str, str, int], int] = {}
    article_calls: list[dict[str, object]] = []
    commercial_calls: list[dict[str, object]] = []

    def fake_get_or_create_article(_db, **kwargs):
        article_calls.append(kwargs)
        key = (kwargs["dci"], kwargs["nomenclature"], kwargs["famille_code"])
        identities.setdefault(key, len(identities) + 1)
        return SimpleNamespace(id_article=identities[key])

    def fake_upsert_commercial(_db, **kwargs):
        commercial_calls.append(kwargs)

    monkeypatch.setattr(
        import_service.import_insertion_service.import_repository,
        "get_or_create_article",
        fake_get_or_create_article,
    )
    monkeypatch.setattr(
        import_service.import_insertion_service.import_repository,
        "upsert_commercial",
        fake_upsert_commercial,
    )
    monkeypatch.setattr(
        import_service.import_audit_service,
        "create_import_audit_log",
        lambda db, id_user, payload: SimpleNamespace(action="audit action"),
    )

    response = import_service.run_import_pipeline_from_dataframe(
        db,
        pd.DataFrame(
            [
                {
                    "Id Articulo": 1001,
                    "Articulo": "DOLIPRANE CP 500MG (PARACETAMOL)",
                    "Stock": 10,
                    "Prix": 2.5,
                    "Lot": "L-1",
                    "Date peremption": "2027-01-01",
                    "DCI": "PARACETAMOL",
                    "Famille code": 900,
                    "Depot": 2,
                },
                {
                    "Id Articulo": 1002,
                    "Articulo": "PARALGAN CP 500MG (PARACETAMOL)",
                    "Stock": 8,
                    "Prix": 2.7,
                    "Lot": "L-2",
                    "Date peremption": "2027-01-01",
                    "DCI": "PARACETAMOL",
                    "Famille code": 900,
                    "Depot": 2,
                },
                {
                    "Id Articulo": 2001,
                    "Articulo": "PACEMAKER DOUBLE CHAMBRE A 2 SONDES A VIS ET DE... (ABBOTT)",
                    "Stock": 3,
                    "Prix": 500,
                    "Lot": "D-1",
                    "Date peremption": "2027-01-01",
                    "DCI": "Pas de Dci",
                    "Famille code": 900,
                    "Depot": 2,
                },
                {
                    "Id Articulo": 2002,
                    "Articulo": "DAPI COUNTERSTAIN (0.1UG/ML) 1ML",
                    "Stock": 4,
                    "Prix": 15,
                    "Lot": "R-1",
                    "Date peremption": "2027-01-01",
                    "DCI": "Pas de Dci",
                    "Famille code": 900,
                    "Depot": 2,
                },
                {
                    "Id Articulo": 2003,
                    "Articulo": "ENVISION FLEX +RABBIT(LINKER)",
                    "Stock": 5,
                    "Prix": 20,
                    "Lot": "R-2",
                    "Date peremption": "2027-01-01",
                    "DCI": "Pas de Dci",
                    "Famille code": 900,
                    "Depot": 2,
                },
                {
                    "Id Articulo": 2004,
                    "Articulo": "EC HPLC COLUMN (ANALYTICAL)",
                    "Stock": 6,
                    "Prix": 25,
                    "Lot": "R-3",
                    "Date peremption": "2027-01-01",
                    "DCI": "Pas de Dci",
                    "Famille code": 900,
                    "Depot": 2,
                },
                {
                    "Id Articulo": 2005,
                    "Articulo": "SYN RESORB_1/0_CR 3/8 25-30MM_75CM (ACIDE POLYGLYCOLIQUE)",
                    "Stock": 7,
                    "Prix": 30,
                    "Lot": "D-2",
                    "Date peremption": "2027-01-01",
                    "DCI": "Pas de Dci",
                    "Famille code": 900,
                    "Depot": 2,
                },
            ]
        ),
        import_class=ImportClass.articles,
        file_name="articles.xlsx",
    )

    assert response.success is True
    assert db.commits == 1
    assert [call["nomenclature"] for call in article_calls] == [
        "PARACETAMOL CP 500MG",
        "PARACETAMOL CP 500MG",
        "PACEMAKER DOUBLE CHAMBRE A 2 SONDES A VIS ET DE... (ABBOTT)",
        "DAPI COUNTERSTAIN (0.1UG/ML) 1ML",
        "ENVISION FLEX +RABBIT(LINKER)",
        "EC HPLC COLUMN (ANALYTICAL)",
        "SYN RESORB_1/0_CR 3/8 25-30MM_75CM (ACIDE POLYGLYCOLIQUE)",
    ]
    assert commercial_calls[0]["id_article"] == commercial_calls[1]["id_article"]
    assert commercial_calls[0]["articulo"] == "DOLIPRANE CP 500MG (PARACETAMOL)"
    assert commercial_calls[1]["articulo"] == "PARALGAN CP 500MG (PARACETAMOL)"
    assert not {"ABBOTT", "LINKER", "ANALYTICAL", "ACIDE POLYGLYCOLIQUE"} & {
        call["nomenclature"] for call in article_calls
    }
