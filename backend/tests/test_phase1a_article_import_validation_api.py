from __future__ import annotations

from io import BytesIO

import pandas as pd
import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.skip(
    reason=(
        "Legacy Phase 1A tests target the retired CSV/idarticulo article validation "
        "contract. Current XLSX import validation is covered by test_import_endpoints.py "
        "and test_import_validation_service.py."
    )
)


def _post_validation_file(
    client: TestClient,
    *,
    file_name: str,
    file_bytes: bytes,
    content_type: str = "application/octet-stream",
):
    return client.post(
        "/api/v1/imports/articles/validate",
        files={"file": (file_name, file_bytes, content_type)},
    )


def _csv_bytes(rows: list[str]) -> bytes:
    return "\n".join(rows).encode("utf-8")


def _xlsx_bytes(dataframe: pd.DataFrame) -> bytes:
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        dataframe.to_excel(writer, index=False)
    return output.getvalue()


def test_articles_validate_accepts_valid_csv(client: TestClient) -> None:
    csv_content = _csv_bytes(
        [
            "Article,idarticulo",
            "Paracetamol,ART-100",
            "Ibuprofen,ART-101",
        ]
    )
    response = _post_validation_file(client, file_name="pytest_articles.csv", file_bytes=csv_content, content_type="text/csv")
    assert response.status_code == 200
    payload = response.json()
    assert payload["is_valid"] is True
    assert payload["missing_required_columns"] == []
    assert payload["row_issues"]["missing_article_count"] == 0
    assert payload["row_issues"]["missing_idarticulo_count"] == 0


def test_articles_validate_accepts_valid_excel(client: TestClient) -> None:
    xlsx_content = _xlsx_bytes(
        pd.DataFrame(
            {
                "Article": ["Amoxicillin", "Ceftriaxone"],
                "idarticulo": ["ART-201", "ART-202"],
            }
        )
    )
    response = _post_validation_file(client, file_name="pytest_articles.xlsx", file_bytes=xlsx_content)
    assert response.status_code == 200
    payload = response.json()
    assert payload["is_valid"] is True
    assert payload["total_rows"] == 2


def test_articles_validate_rejects_unsupported_extension(client: TestClient) -> None:
    response = _post_validation_file(client, file_name="pytest_articles.txt", file_bytes=b"Article,idarticulo\nA,1")
    assert response.status_code == 400
    payload = response.json()
    assert payload["is_valid"] is False
    assert payload["errors"] == [
        "Unsupported file type. Accepted formats are: .csv, .xlsx, .xls, .xlsm, .xltx, .xltm."
    ]


def test_articles_validate_rejects_empty_file(client: TestClient) -> None:
    response = _post_validation_file(client, file_name="pytest_articles.csv", file_bytes=b"")
    assert response.status_code == 400
    payload = response.json()
    assert payload["is_valid"] is False
    assert "uploaded file is empty" in payload["errors"][0].lower()


def test_articles_validate_rejects_missing_article_column(client: TestClient) -> None:
    csv_content = _csv_bytes(["idarticulo", "ART-1"])
    response = _post_validation_file(client, file_name="pytest_missing_article.csv", file_bytes=csv_content, content_type="text/csv")
    assert response.status_code == 400
    payload = response.json()
    assert payload["missing_required_columns"] == ["Article"]


def test_articles_validate_rejects_missing_idarticulo_column(client: TestClient) -> None:
    csv_content = _csv_bytes(["Article", "Paracetamol"])
    response = _post_validation_file(client, file_name="pytest_missing_id.csv", file_bytes=csv_content, content_type="text/csv")
    assert response.status_code == 400
    payload = response.json()
    assert payload["missing_required_columns"] == ["idarticulo"]


def test_articles_validate_accepts_article_lowercase_header(client: TestClient) -> None:
    csv_content = _csv_bytes(["article,idarticulo", "Paracetamol,ART-1"])
    response = _post_validation_file(client, file_name="pytest_header_article_lower.csv", file_bytes=csv_content, content_type="text/csv")
    assert response.status_code == 200
    assert response.json()["is_valid"] is True


def test_articles_validate_accepts_article_uppercase_header(client: TestClient) -> None:
    csv_content = _csv_bytes(["ARTICLE,idarticulo", "Paracetamol,ART-1"])
    response = _post_validation_file(client, file_name="pytest_header_article_upper.csv", file_bytes=csv_content, content_type="text/csv")
    assert response.status_code == 200
    assert response.json()["is_valid"] is True


def test_articles_validate_accepts_idarticulo_space_header(client: TestClient) -> None:
    csv_content = _csv_bytes(["Article,id articulo", "Paracetamol,ART-1"])
    response = _post_validation_file(client, file_name="pytest_header_id_space.csv", file_bytes=csv_content, content_type="text/csv")
    assert response.status_code == 200
    assert response.json()["is_valid"] is True


def test_articles_validate_accepts_idarticulo_underscore_header(client: TestClient) -> None:
    csv_content = _csv_bytes(["Article,id_articulo", "Paracetamol,ART-1"])
    response = _post_validation_file(client, file_name="pytest_header_id_underscore.csv", file_bytes=csv_content, content_type="text/csv")
    assert response.status_code == 200
    assert response.json()["is_valid"] is True


def test_articles_validate_rejects_when_article_column_empty_for_all_rows(client: TestClient) -> None:
    csv_content = _csv_bytes(["Article,idarticulo", ",ART-1", " ,ART-2"])
    response = _post_validation_file(client, file_name="pytest_all_article_empty.csv", file_bytes=csv_content, content_type="text/csv")
    assert response.status_code == 400
    payload = response.json()
    assert payload["errors"] == ["Invalid article database file. The Article column is empty for all rows."]


def test_articles_validate_rejects_when_idarticulo_column_empty_for_all_rows(client: TestClient) -> None:
    csv_content = _csv_bytes(["Article,idarticulo", "Paracetamol,", "Ibuprofen, "])
    response = _post_validation_file(client, file_name="pytest_all_id_empty.csv", file_bytes=csv_content, content_type="text/csv")
    assert response.status_code == 400
    payload = response.json()
    assert payload["errors"] == ["Invalid article database file. The idarticulo column is empty for all rows."]


def test_articles_validate_returns_warning_for_partial_missing_article(client: TestClient) -> None:
    csv_content = _csv_bytes(["Article,idarticulo", "Paracetamol,ART-1", ",ART-2"])
    response = _post_validation_file(client, file_name="pytest_partial_article_empty.csv", file_bytes=csv_content, content_type="text/csv")
    assert response.status_code == 200
    payload = response.json()
    assert payload["is_valid"] is True
    assert payload["row_issues"]["missing_article_count"] == 1
    assert len(payload["warnings"]) >= 1


def test_articles_validate_returns_warning_for_partial_missing_idarticulo(client: TestClient) -> None:
    csv_content = _csv_bytes(["Article,idarticulo", "Paracetamol,ART-1", "Ibuprofen,"])
    response = _post_validation_file(client, file_name="pytest_partial_id_empty.csv", file_bytes=csv_content, content_type="text/csv")
    assert response.status_code == 200
    payload = response.json()
    assert payload["is_valid"] is True
    assert payload["row_issues"]["missing_idarticulo_count"] == 1
    assert len(payload["warnings"]) >= 1


def test_articles_validate_counts_conflicting_article_names_for_same_id(client: TestClient) -> None:
    csv_content = _csv_bytes(["Article,idarticulo", "Paracetamol,ART-1", "Ibuprofen,ART-1"])
    response = _post_validation_file(client, file_name="pytest_conflicting_names.csv", file_bytes=csv_content, content_type="text/csv")
    assert response.status_code == 200
    payload = response.json()
    assert payload["is_valid"] is True
    assert payload["row_issues"]["conflicting_article_names_count"] == 1
    assert any("different Article names" in warning for warning in payload["warnings"])


def test_articles_validate_does_not_count_same_name_duplicates_as_conflict(client: TestClient) -> None:
    csv_content = _csv_bytes(["Article,idarticulo", "Paracetamol,ART-1", "Paracetamol,ART-1"])
    response = _post_validation_file(client, file_name="pytest_same_name_duplicates.csv", file_bytes=csv_content, content_type="text/csv")
    assert response.status_code == 200
    payload = response.json()
    assert payload["is_valid"] is True
    assert payload["row_issues"]["conflicting_article_names_count"] == 0
