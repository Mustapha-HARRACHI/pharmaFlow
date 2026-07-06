import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.endpoints import imports
from app.schemas.imports import ImportClass, ImportStatus


def test_validate_upload_extension_accepts_xlsx() -> None:
    assert imports._validate_upload_extension("inventaire.xlsx") is True


def test_validate_upload_extension_rejects_non_xlsx() -> None:
    assert imports._validate_upload_extension("inventaire.csv") is False


def test_build_failed_validation_response_uses_french_message() -> None:
    response = imports._build_failed_validation_response(
        import_class=ImportClass.articles,
        file_name="inventaire.csv",
        file_size_bytes=0,
        message="Format invalide. Seuls les fichiers .xlsx sont acceptés.",
    )

    assert response.is_valid is False
    assert response.summary.status == ImportStatus.failed
    assert response.summary.message == "Format invalide. Seuls les fichiers .xlsx sont acceptés."
    assert response.summary.errors[0].message == "Format invalide. Seuls les fichiers .xlsx sont acceptés."


def test_build_failed_execution_response_uses_import_class() -> None:
    response = imports._build_failed_execution_response(
        import_class=ImportClass.consommations,
        file_name="consommations.csv",
        file_size_bytes=0,
        message="Format invalide. Seuls les fichiers .xlsx sont acceptés.",
    )

    assert response.success is False
    assert response.summary.import_class == ImportClass.consommations
    assert response.summary.status == ImportStatus.failed


def test_import_consommations_endpoint_rejects_when_articles_table_is_empty(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        imports.import_service,
        "has_articles_for_consumption_import",
        lambda _db: False,
    )

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            imports.import_consommations(
                file=SimpleNamespace(filename="pytest_consommations.xlsx"),
                current_user=SimpleNamespace(id_user=1),
                db=object(),
            )
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == "Importation impossible : veuillez d’abord importer la classe Articles."


def test_import_consommations_endpoint_allows_when_articles_exist(
    monkeypatch,
) -> None:
    calls: list[ImportClass] = []

    async def fake_execute_import_upload(file, db, import_class, current_user):
        calls.append(import_class)
        return SimpleNamespace(success=True)

    monkeypatch.setattr(
        imports.import_service,
        "has_articles_for_consumption_import",
        lambda _db: True,
    )
    monkeypatch.setattr(imports, "_execute_import_upload", fake_execute_import_upload)

    response = asyncio.run(
        imports.import_consommations(
            file=SimpleNamespace(filename="pytest_consommations.xlsx"),
            current_user=SimpleNamespace(id_user=1),
            db=object(),
        )
    )

    assert response.success is True
    assert calls == [ImportClass.consommations]
