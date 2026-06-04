from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, or_
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.main import app
from app.models import Article, AuditLog, Commercial, Consommation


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
    db_session.execute(
        delete(Consommation).where(Consommation.article.ilike("%PYTEST%"))
    )
    db_session.execute(
        delete(Commercial).where(
            or_(
                Commercial.articulo.ilike("%PYTEST%"),
                Commercial.idarticulo >= 9_000_000,
            )
        )
    )
    db_session.execute(
        delete(Article).where(
            or_(
                Article.dci.ilike("%PYTEST%"),
                Article.nomenclature.ilike("%PYTEST%"),
            )
        )
    )
    db_session.execute(delete(AuditLog).where(AuditLog.action.ilike("%pytest%")))
    db_session.commit()
