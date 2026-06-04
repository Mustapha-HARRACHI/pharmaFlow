from dataclasses import dataclass

from app.schemas.imports import ImportClass
from app.services import import_audit_service
from app.services.import_audit_service import (
    ImportAuditPayload,
    build_error_report_text,
    build_import_audit_action,
    create_import_audit_log,
    format_import_class_label,
)


@dataclass
class FakeAuditLog:
    id_user: int | None
    action: str


def test_format_import_class_label_returns_articles() -> None:
    assert format_import_class_label(ImportClass.articles) == "Articles"


def test_format_import_class_label_returns_consommations() -> None:
    assert format_import_class_label(ImportClass.consommations) == "Consommations"


def test_build_error_report_text_returns_none_when_no_errors() -> None:
    assert build_error_report_text([]) == "none"


def test_build_error_report_text_truncates_and_appends_remaining_count() -> None:
    errors = ["Erreur 1", "Erreur 2", "Erreur 3", "Erreur 4"]

    assert build_error_report_text(errors, max_errors=2) == "Erreur 1 ; Erreur 2 ; ... (+2 autres erreurs)"


def test_build_import_audit_action_for_articles_contains_expected_fields() -> None:
    action = build_import_audit_action(
        ImportAuditPayload(
            import_class=ImportClass.articles,
            file_name="inventaire_q3.xlsx",
            file_size_bytes=2516582,
            rows_total=1024,
            rows_accepted=1000,
            rows_rejected=24,
            duplicates_count=5,
            empty_cells_count=12,
            rows_inserted_or_updated=980,
            rows_skipped=20,
            status="success",
            error_report=["Ligne 1 invalide"],
        )
    )

    assert "Importation Articles" in action
    assert "file_name=inventaire_q3.xlsx" in action
    assert "rows_total=1024" in action
    assert "rows_inserted_or_updated=980" in action
    assert "status=success" in action


def test_build_import_audit_action_for_consommations_starts_with_label() -> None:
    action = build_import_audit_action(
        ImportAuditPayload(
            import_class=ImportClass.consommations,
            file_name="consommations.xlsx",
        )
    )

    assert action.startswith("Importation Consommations")


def test_create_import_audit_log_calls_repository_with_built_action(monkeypatch) -> None:
    calls: list[dict[str, object]] = []

    def fake_create_audit_log(db, *, id_user, action):
        calls.append({"db": db, "id_user": id_user, "action": action})
        return FakeAuditLog(id_user=id_user, action=action)

    monkeypatch.setattr(import_audit_service.import_repository, "create_audit_log", fake_create_audit_log)
    db = object()
    payload = ImportAuditPayload(
        import_class=ImportClass.articles,
        file_name="inventaire_q3.xlsx",
        rows_total=10,
        rows_inserted_or_updated=9,
        rows_skipped=1,
    )

    audit_log = create_import_audit_log(db, id_user=7, payload=payload)

    assert audit_log.id_user == 7
    assert calls[0]["db"] is db
    assert calls[0]["id_user"] == 7
    assert "Importation Articles" in str(calls[0]["action"])
    assert "rows_inserted_or_updated=9" in str(calls[0]["action"])
