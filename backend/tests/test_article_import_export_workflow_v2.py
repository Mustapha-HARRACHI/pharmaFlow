from __future__ import annotations

import pytest

pytestmark = pytest.mark.skip(
    "Legacy Phase 2/3 import/export workflow tests target removed models "
    "(ArticleItem, ImportBatch, RawData) and obsolete CSV/ZIP endpoints. "
    "Current import/export behavior is covered by the active import and export test suites.",
)

import csv
from io import BytesIO, StringIO
from zipfile import ZipFile

import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

REQUIRED_COLUMNS = [
    "Depot",
    "code DCI",
    "dci",
    "idarticulo",
    "familia",
    "grupo",
    "subgrupo",
    "Article",
    "Lot",
    "Date permp",
    "Date 1er entree",
    "Point Cmd",
    "stockminimo",
    "stockmaximo",
    "Stock",
]


def _base_row(
    *,
    article_id: str = "PYTEST-ART-001",
    article_name: str = "Original Article (Paracetamol) 500 mg tablet",
    depot: str = "Central Depot",
) -> dict[str, str]:
    return {
        "Depot": depot,
        "code DCI": "DCI-001",
        "dci": "Paracetamol",
        "idarticulo": article_id,
        "familia": "10",
        "grupo": "G1",
        "subgrupo": "SG1",
        "Article": article_name,
        "Lot": "LOT-1",
        "Date permp": "31/12/2026",
        "Date 1er entree": "01/01/2026",
        "Point Cmd": "5",
        "stockminimo": "2",
        "stockmaximo": "50",
        "Stock": "20",
    }


def _xlsx_bytes(rows: list[dict[str, str]], *, drop_columns: set[str] | None = None) -> bytes:
    columns = [column for column in REQUIRED_COLUMNS if not drop_columns or column not in drop_columns]
    dataframe = pd.DataFrame(rows, columns=columns)
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        dataframe.to_excel(writer, index=False)
    return output.getvalue()


def _import_articles(client: TestClient, file_name: str, file_bytes: bytes):
    return client.post(
        "/api/v1/imports/articles",
        files={"file": (file_name, file_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )


def test_valid_xlsx_article_import_passes(client: TestClient, cleanup_import_test_data: None) -> None:
    payload = _xlsx_bytes([_base_row(article_id="PYTEST-ART-VALID-1")])
    response = _import_articles(client, "pytest_valid_articles.xlsx", payload)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"success", "partial_success"}
    assert body["raw_rows_inserted"] == 1
    assert body["article_items_inserted"] == 1


def test_non_xlsx_file_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/v1/imports/articles",
        files={"file": ("pytest_invalid.csv", b"csv", "text/csv")},
    )
    assert response.status_code == 400
    assert "Accepted format is: .xlsx." in response.json()["detail"]


def test_missing_required_column_returns_400_and_writes_nothing(
    client: TestClient,
    db_session: Session,
    cleanup_import_test_data: None,
) -> None:
    before_batches = int(
        db_session.scalar(
            select(func.count(ImportBatch.id)).where(ImportBatch.file_name == "pytest_missing_column.xlsx")
        )
        or 0
    )
    payload = _xlsx_bytes([_base_row(article_id="PYTEST-ART-MISS-1")], drop_columns={"Stock"})
    response = _import_articles(client, "pytest_missing_column.xlsx", payload)
    assert response.status_code == 400
    assert "Missing required columns" in response.json()["detail"]
    after_batches = int(
        db_session.scalar(
            select(func.count(ImportBatch.id)).where(ImportBatch.file_name == "pytest_missing_column.xlsx")
        )
        or 0
    )
    assert after_batches == before_batches


def test_raw_data_append_only_stores_original_values(
    client: TestClient,
    db_session: Session,
    cleanup_import_test_data: None,
) -> None:
    source_article = "Original Name (Amoxicillin) 250 mg capsule"
    source_stock = "25"
    payload = _xlsx_bytes([
        {
            **_base_row(article_id="PYTEST-ART-RAW-1", article_name=source_article),
            "Stock": source_stock,
        }
    ])
    response = _import_articles(client, "pytest_raw_append_only.xlsx", payload)
    assert response.status_code == 200
    batch_id = response.json()["import_batch_id"]

    raw_row = db_session.scalar(
        select(RawData)
        .where(RawData.import_batch_id == batch_id)
        .order_by(RawData.id.asc())
        .limit(1)
    )
    assert raw_row is not None
    assert raw_row.article == source_article
    assert raw_row.stock == source_stock
    assert raw_row.date_1er_entree is None or "00:00:00" not in raw_row.date_1er_entree


def test_preprocessing_fills_article_items_without_modifying_raw_data(
    client: TestClient,
    db_session: Session,
    cleanup_import_test_data: None,
) -> None:
    source_article = "Base Label (Ibuprofen) 400 mg tablet"
    payload = _xlsx_bytes([_base_row(article_id="PYTEST-ART-PRE-1", article_name=source_article)])
    response = _import_articles(client, "pytest_preprocessing.xlsx", payload)
    assert response.status_code == 200

    item = db_session.scalar(select(ArticleItem).where(ArticleItem.his_article_id == "PYTEST-ART-PRE-1"))
    raw_row = db_session.scalar(select(RawData).where(RawData.idarticulo == "PYTEST-ART-PRE-1"))
    assert item is not None
    assert raw_row is not None
    assert item.name == "IBUPROFEN 400MG"
    assert raw_row.article == source_article


def test_article_import_ignores_non_positive_or_non_integer_stock_in_normalized_item(
    client: TestClient,
    db_session: Session,
    cleanup_import_test_data: None,
) -> None:
    payload = _xlsx_bytes(
        [
            {**_base_row(article_id="PYTEST-ART-STOCK-DEC"), "Stock": "10.5"},
            {**_base_row(article_id="PYTEST-ART-STOCK-NEG"), "Stock": "-7"},
            {**_base_row(article_id="PYTEST-ART-STOCK-ZERO"), "Stock": "0"},
        ]
    )
    response = _import_articles(client, "pytest_invalid_stock_values.xlsx", payload)
    assert response.status_code == 200

    for article_id in ("PYTEST-ART-STOCK-DEC", "PYTEST-ART-STOCK-NEG", "PYTEST-ART-STOCK-ZERO"):
        item = db_session.scalar(select(ArticleItem).where(ArticleItem.his_article_id == article_id))
        assert item is not None
        assert item.stock is None


def test_article_items_uses_internal_id_and_his_article_id(
    client: TestClient,
    db_session: Session,
    cleanup_import_test_data: None,
) -> None:
    payload = _xlsx_bytes([_base_row(article_id="PYTEST-ART-ID-1")])
    response = _import_articles(client, "pytest_internal_id.xlsx", payload)
    assert response.status_code == 200

    item = db_session.scalar(select(ArticleItem).where(ArticleItem.his_article_id == "PYTEST-ART-ID-1"))
    assert item is not None
    assert isinstance(item.id, int)
    assert item.his_article_id == "PYTEST-ART-ID-1"
    assert str(item.id) != item.his_article_id


def test_same_idarticulo_does_not_create_duplicate_article_items(
    client: TestClient,
    db_session: Session,
    cleanup_import_test_data: None,
) -> None:
    payload = _xlsx_bytes(
        [
            _base_row(article_id="PYTEST-ART-DUP-1", article_name="First Name (Cefixime) 100 mg tablet"),
            _base_row(article_id="PYTEST-ART-DUP-1", article_name="Second Name (Cefixime) 200 mg tablet"),
        ]
    )
    response = _import_articles(client, "pytest_duplicate_id.xlsx", payload)
    assert response.status_code == 200

    count = int(
        db_session.scalar(
            select(func.count(ArticleItem.id)).where(ArticleItem.his_article_id == "PYTEST-ART-DUP-1")
        )
        or 0
    )
    assert count == 1


def test_duplicate_idarticulo_is_reported_in_analysis(client: TestClient, cleanup_import_test_data: None) -> None:
    payload = _xlsx_bytes(
        [
            _base_row(article_id="PYTEST-ART-AN-DUP-1"),
            _base_row(article_id="PYTEST-ART-AN-DUP-1"),
        ]
    )
    response = _import_articles(client, "pytest_analysis_duplicates.xlsx", payload)
    assert response.status_code == 200
    batch_id = response.json()["import_batch_id"]

    analysis = client.get(f"/api/v1/imports/{batch_id}/analysis")
    assert analysis.status_code == 200
    assert analysis.json()["duplicated_idarticulo_count"] >= 1


def test_empty_idarticulo_row_is_counted_as_rejected_row(client: TestClient, cleanup_import_test_data: None) -> None:
    payload = _xlsx_bytes(
        [
            _base_row(article_id="PYTEST-ART-REJECT-ID-1"),
            _base_row(article_id="", article_name="Valid Name (Linezolid) 600 mg tablet"),
        ]
    )
    response = _import_articles(client, "pytest_rejected_empty_id.xlsx", payload)
    assert response.status_code == 200
    assert response.json()["rejected_rows"]["missing_idarticulo_count"] == 1


def test_empty_article_row_is_counted_as_rejected_row(client: TestClient, cleanup_import_test_data: None) -> None:
    payload = _xlsx_bytes(
        [
            _base_row(article_id="PYTEST-ART-REJECT-ARTICLE-1"),
            _base_row(article_id="PYTEST-ART-REJECT-ARTICLE-2", article_name=""),
        ]
    )
    response = _import_articles(client, "pytest_rejected_empty_article.xlsx", payload)
    assert response.status_code == 200
    assert response.json()["rejected_rows"]["missing_article_count"] == 1


def test_import_appears_in_list_imports_endpoint(client: TestClient, cleanup_import_test_data: None) -> None:
    payload = _xlsx_bytes([_base_row(article_id="PYTEST-ART-LIST-1")])
    response = _import_articles(client, "pytest_activity_list.xlsx", payload)
    assert response.status_code == 200
    batch_id = response.json()["import_batch_id"]

    activity = client.get("/api/v1/imports?limit=5&offset=0")
    assert activity.status_code == 200
    assert any(item["id"] == batch_id for item in activity.json())


def test_analysis_endpoint_returns_expected_payload(client: TestClient, cleanup_import_test_data: None) -> None:
    payload = _xlsx_bytes([_base_row(article_id="PYTEST-ART-ANALYSIS-1")])
    response = _import_articles(client, "pytest_analysis_payload.xlsx", payload)
    assert response.status_code == 200
    batch_id = response.json()["import_batch_id"]

    analysis = client.get(f"/api/v1/imports/{batch_id}/analysis")
    assert analysis.status_code == 200
    body = analysis.json()
    assert body["file_name"] == "pytest_analysis_payload.xlsx"
    assert "missing_values_by_column" in body
    assert "rejected_columns" in body
    assert "rejected_rows" in body
    assert "head_preview" in body
    assert body["rejected_rows"]["missing_idarticulo_count"] == 0
    assert body["rejected_rows"]["missing_article_count"] == 0
    assert len(body["head_preview"]) >= 1
    first_preview_row = body["head_preview"][0]
    assert "Depot" in first_preview_row
    assert "Article" in first_preview_row
    assert "idarticulo" in first_preview_row
    assert "NUMERO" not in first_preview_row
    assert "FECHA" not in first_preview_row
    assert "QTE" not in first_preview_row
    assert "SERVICE" not in first_preview_row


def test_analysis_endpoint_includes_rejected_columns(client: TestClient, cleanup_import_test_data: None) -> None:
    rows = [_base_row(article_id="PYTEST-ART-EXTRA-COL-1")]
    dataframe = pd.DataFrame(rows, columns=[*REQUIRED_COLUMNS, "NUMERO"])
    dataframe["NUMERO"] = ["TX-123"]

    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        dataframe.to_excel(writer, index=False)

    response = _import_articles(client, "pytest_rejected_columns.xlsx", output.getvalue())
    assert response.status_code == 200
    batch_id = response.json()["import_batch_id"]

    analysis = client.get(f"/api/v1/imports/{batch_id}/analysis")
    assert analysis.status_code == 200
    assert "NUMERO" in analysis.json()["rejected_columns"]


def test_analysis_endpoint_includes_rejected_rows_counts_and_samples(
    client: TestClient,
    cleanup_import_test_data: None,
) -> None:
    payload = _xlsx_bytes(
        [
            _base_row(article_id="PYTEST-ART-ROWS-1", article_name="Valid Article"),
            _base_row(article_id="", article_name="Missing ID row"),
            _base_row(article_id="PYTEST-ART-ROWS-3", article_name=""),
        ]
    )
    response = _import_articles(client, "pytest_rejected_rows_details.xlsx", payload)
    assert response.status_code == 200
    batch_id = response.json()["import_batch_id"]

    analysis = client.get(f"/api/v1/imports/{batch_id}/analysis")
    assert analysis.status_code == 200
    rejected_rows = analysis.json()["rejected_rows"]
    assert rejected_rows["missing_idarticulo_and_article_count"] == 0
    assert rejected_rows["missing_idarticulo_count"] == 1
    assert rejected_rows["missing_article_count"] == 1
    assert len(rejected_rows["sample_missing_idarticulo_rows"]) >= 1
    assert len(rejected_rows["sample_missing_article_rows"]) >= 1


def test_database_summary_endpoint_returns_table_metadata(client: TestClient) -> None:
    response = client.get("/api/v1/exports/database-summary")
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload, list)
    assert any(row["table_name"] == "raw_data" for row in payload)


def test_database_zip_endpoint_returns_zip_file(client: TestClient) -> None:
    response = client.get("/api/v1/exports/database.zip")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/zip")


def test_zip_contains_csv_files_for_allowed_tables(client: TestClient) -> None:
    response = client.get("/api/v1/exports/database.zip")
    assert response.status_code == 200

    with ZipFile(BytesIO(response.content)) as archive:
        names = set(archive.namelist())
    assert "import_batches.csv" in names
    assert "raw_data.csv" in names
    assert "article_items.csv" in names
    assert "services.csv" in names
    assert "daily_consumptions.csv" in names
    assert "audit_logs.csv" in names


def test_zip_excludes_users_table_and_hashed_password_column(client: TestClient) -> None:
    response = client.get("/api/v1/exports/database.zip")
    assert response.status_code == 200

    with ZipFile(BytesIO(response.content)) as archive:
        names = set(archive.namelist())
        assert "users.csv" not in names
        for csv_name in names:
            csv_content = archive.read(csv_name).decode("utf-8")
            reader = csv.reader(StringIO(csv_content))
            header = next(reader, [])
            assert "hashed_password" not in header
