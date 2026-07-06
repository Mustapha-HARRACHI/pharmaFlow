from __future__ import annotations

import pytest

pytestmark = pytest.mark.skip(
    "Legacy Phase 3 import/export API tests target removed models "
    "(ConsumptionData, ImportBatch, RawData) and obsolete response shapes. "
    "Current import/export behavior is covered by the active import and export test suites.",
)

from io import BytesIO

import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def test_health_endpoint_still_works(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"


def test_import_endpoint_rejects_non_supported_file(client: TestClient) -> None:
    response = client.post(
        "/api/v1/imports/consumptions",
        files={"file": ("not_excel.txt", b"plain text", "text/plain")},
    )
    assert response.status_code == 400
    assert "Only Excel files (.xlsx) are supported." in response.json()["detail"]


def test_import_endpoint_accepts_xlsx(
    client: TestClient,
    db_session: Session,
    cleanup_import_test_data: None,
) -> None:
    output = BytesIO()
    dataframe = pd.DataFrame(
        [
            {
                "code_dci": "A01",
                "dci": "Item A",
                "numero": "1",
                "fecha": "2026-05-01",
                "idarticulo": "ART-001",
                "familia": "1",
                "grupo": "G1",
                "subgrupo": "1",
                "article": "Test Article",
                "qte": "12.5",
                "Service": "Central Pharmacy",
            }
        ]
    )
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        dataframe.to_excel(writer, index=False)
    xlsx_content = output.getvalue()

    response = client.post(
        "/api/v1/imports/consumptions",
        files={"file": ("pytest_import.xlsx", xlsx_content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] in {"success", "partial_success"}
    assert payload["file_name"] == "pytest_import.xlsx"
    assert payload["raw_rows_inserted"] == 0
    assert payload["file_size"] > 0

    batch_id = payload["import_batch_id"]
    raw_rows = int(
        db_session.scalar(select(func.count(RawData.id)).where(RawData.import_batch_id == batch_id)) or 0
    )
    consumptions_rows = int(
        db_session.scalar(select(func.count(ConsumptionData.id)).where(ConsumptionData.import_batch_id == batch_id)) or 0
    )
    assert raw_rows == 0
    assert consumptions_rows == 1


def test_import_listing_endpoint_works(client: TestClient) -> None:
    response = client.get("/api/v1/imports")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_import_analysis_response_structure_is_valid_for_article_workflow(
    client: TestClient,
    db_session: Session,
    cleanup_import_test_data: None,
) -> None:
    batch = ImportBatch(file_name="pytest_analysis_article.xlsx", rows_count=3)
    db_session.add(batch)
    db_session.flush()

    analysis_payload = {
        "import_batch_id": batch.id,
        "status": "partial_success",
        "file_name": batch.file_name,
        "rows_count": 3,
        "columns_count": 15,
        "detected_columns": [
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
        ],
        "missing_values_total": 1,
        "missing_values_by_column": [{"column": "Lot", "missing_count": 1}],
        "duplicated_idarticulo_count": 0,
        "total_empty_values": 1,
        "rejected_columns": [],
        "rejected_rows": {
            "missing_idarticulo_and_article_count": 0,
            "missing_idarticulo_count": 1,
            "missing_article_count": 1,
            "sample_missing_idarticulo_rows": [{"row_index": 2, "idarticulo": None, "article": "Row"}],
            "sample_missing_article_rows": [{"row_index": 3, "idarticulo": "A-3", "article": None}],
        },
        "head_preview": [
            {
                "Depot": "D1",
                "code DCI": "C1",
                "dci": "Test DCI",
                "idarticulo": "A-1",
                "familia": "F1",
                "grupo": "G1",
                "subgrupo": "SG1",
                "Article": "Test Article",
                "Lot": "L1",
                "Date permp": "01/01/2030",
                "Date 1er entree": "01/01/2025",
                "Point Cmd": "10",
                "stockminimo": "2",
                "stockmaximo": "20",
                "Stock": "7",
            }
        ],
        "raw_rows_inserted": 3,
        "article_items_inserted": 2,
        "article_items_updated": 0,
        "skipped_article_rows": 1,
    }

    log = AuditLog(
        action="IMPORT_ARTICLE_DATABASE",
        entity_type="import_batches",
        entity_id=str(batch.id),
        description="pytest article import analysis",
        metadata_=analysis_payload,
    )
    db_session.add(log)
    db_session.commit()

    response = client.get(f"/api/v1/imports/{batch.id}/analysis")
    assert response.status_code == 200
    payload = response.json()
    assert payload["import_batch_id"] == batch.id
    assert payload["status"] == "partial_success"
    assert "missing_values_by_column" in payload
    assert "rejected_columns" in payload
    assert payload["rejected_rows"]["missing_idarticulo_and_article_count"] == 0
    assert payload["rejected_rows"]["missing_idarticulo_count"] == 1
    assert payload["rejected_rows"]["missing_article_count"] == 1
    assert "head_preview" in payload


def test_import_analysis_ignores_legacy_consumption_metadata(
    client: TestClient,
    db_session: Session,
    cleanup_import_test_data: None,
) -> None:
    batch = ImportBatch(file_name="pytest_legacy_analysis.csv", rows_count=2)
    db_session.add(batch)
    db_session.flush()

    legacy_payload = {
        "import_batch_id": batch.id,
        "status": "partial_success",
        "file_name": batch.file_name,
        "total_rows": 2,
        "total_columns": 4,
        "detected_columns": ["NUMERO", "FECHA", "QTE", "SERVICE"],
        "missing_values_total": 0,
        "missing_values_by_column": [],
        "duplicated_rows_count": 0,
        "raw_rows_inserted": 2,
        "normalized_rows_inserted": 1,
        "skipped_rows": 1,
    }

    log = AuditLog(
        action="IMPORT_FILE",
        entity_type="import_batches",
        entity_id=str(batch.id),
        description="pytest legacy analysis",
        metadata_=legacy_payload,
    )
    db_session.add(log)
    db_session.commit()

    response = client.get(f"/api/v1/imports/{batch.id}/analysis")
    assert response.status_code == 200
    payload = response.json()
    assert payload["detected_columns"] == ["NUMERO", "FECHA", "QTE", "SERVICE"]
    assert payload["rejected_columns"] == []
    assert payload["rows_count"] == 2
    assert payload["columns_count"] == 4
    assert payload["head_preview"] == []


def test_consumption_analysis_reports_rejected_columns_for_extra_fields(
    client: TestClient,
    cleanup_import_test_data: None,
) -> None:
    output = BytesIO()
    dataframe = pd.DataFrame(
        [
            {
                "code_dci": "A01",
                "dci": "Item A",
                "numero": "1",
                "fecha": "2026-05-01",
                "idarticulo": "ART-001",
                "familia": "1",
                "grupo": "G1",
                "subgrupo": "1",
                "article": "Test Article",
                "qte": "8",
                "service_id": "Emergency",
                "test": "x",
                "essay": "y",
            }
        ]
    )
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        dataframe.to_excel(writer, index=False)

    response = client.post(
        "/api/v1/imports/files",
        files={
            "file": (
                "pytest_consumption_extra_columns.xlsx",
                output.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert "test" in payload["rejected_columns"]
    assert "essay" in payload["rejected_columns"]

    analysis = client.get(f"/api/v1/imports/{payload['import_batch_id']}/analysis")
    assert analysis.status_code == 200
    analysis_payload = analysis.json()
    assert "test" in analysis_payload["rejected_columns"]
    assert "essay" in analysis_payload["rejected_columns"]
