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
