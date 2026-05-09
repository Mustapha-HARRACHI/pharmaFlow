from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import AuditLog, ImportBatch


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
    assert "Only Excel/CSV files" in response.json()["detail"]


def test_import_endpoint_accepts_csv(
    client: TestClient,
    cleanup_import_test_data: None,
) -> None:
    csv_content = "\n".join(
        [
            "code_dci,dci,numero,fecha,idarticulo,familia,grupo,subgrupo,article,qte,Service",
            "A01,Item A,TX-1,2026-05-01,ART-001,F1,G1,SG1,Test Article,12.5,Central Pharmacy",
        ]
    ).encode("utf-8")

    response = client.post(
        "/api/v1/imports/consumptions",
        files={"file": ("pytest_import.csv", csv_content, "text/csv")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] in {"success", "partial_success"}
    assert payload["file_name"] == "pytest_import.csv"
    assert payload["raw_rows_inserted"] == 1


def test_import_listing_endpoint_works(client: TestClient) -> None:
    response = client.get("/api/v1/imports")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_import_analysis_response_structure_is_valid(
    client: TestClient,
    db_session: Session,
    cleanup_import_test_data: None,
) -> None:
    batch = ImportBatch(file_name="pytest_analysis.xlsx", rows_count=3)
    db_session.add(batch)
    db_session.flush()

    analysis_payload = {
        "import_batch_id": batch.id,
        "status": "partial_success",
        "file_name": batch.file_name,
        "total_rows": 3,
        "total_columns": 5,
        "detected_columns": ["code_dci", "fecha", "idarticulo", "article", "qte"],
        "missing_values_total": 1,
        "missing_values_by_column": [{"column": "dci", "missing_count": 1}],
        "duplicated_rows_count": 0,
        "raw_rows_inserted": 3,
        "normalized_rows_inserted": 2,
        "skipped_rows": 1,
        "invalid_fecha_count": 1,
        "invalid_qte_count": 0,
        "normalized_rows_count": 2,
        "skipped_rows_count": 1,
        "errors_sample": [{"row_index": 2, "reason": "Invalid fecha", "raw_values": {"fecha": "invalid"}}],
    }

    log = AuditLog(
        action="IMPORT_FILE",
        entity_type="import_batches",
        entity_id=str(batch.id),
        description="pytest import analysis",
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
    assert "errors_sample" in payload
