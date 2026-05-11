from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.main import app
from app.core.database import SessionLocal
from app.models import ArticleItem, AuditLog, ConsumptionData, DailyConsumption, ImportBatch, RawData


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def cleanup_import_test_data(db_session: Session) -> Generator[None, None, None]:
    yield
    batch_ids = list(
        db_session.scalars(
            delete(ImportBatch)
            .where(ImportBatch.file_name.like("pytest_%"))
            .returning(ImportBatch.id)
        )
    )
    if batch_ids:
        db_session.execute(delete(ConsumptionData).where(ConsumptionData.import_batch_id.in_(batch_ids)))
        db_session.execute(delete(DailyConsumption).where(DailyConsumption.import_batch_id.in_(batch_ids)))
        db_session.execute(delete(RawData).where(RawData.import_batch_id.in_(batch_ids)))
        db_session.execute(
            delete(AuditLog).where(
                AuditLog.entity_type == "import_batches",
                AuditLog.entity_id.in_([str(batch_id) for batch_id in batch_ids]),
            )
        )
    db_session.execute(delete(ArticleItem).where(ArticleItem.his_article_id.like("PYTEST-%")))
    db_session.commit()
