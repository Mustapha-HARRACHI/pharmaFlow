from __future__ import annotations

from collections.abc import Generator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.main import app
from app.models import Article, Base, Consommation


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def client(
    db_session: Session,
    auth_headers: dict[str, str],
) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app, headers=auth_headers) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_data_availability_returns_empty_state(client: TestClient) -> None:
    response = client.get("/api/v1/data-availability")

    assert response.status_code == 200
    assert response.json() == {
        "articles_count": 0,
        "consommations_count": 0,
        "has_articles": False,
        "has_consommations": False,
    }


def test_data_availability_counts_articles_and_consommations(
    client: TestClient,
    db_session: Session,
) -> None:
    article = Article(
        dci="PARACETAMOL",
        nomenclature="PYTEST AVAILABILITY PARACETAMOL",
        famille_code=900,
        chaine_froid=False,
        active=True,
    )
    db_session.add(article)
    db_session.flush()
    db_session.add(
        Consommation(
            famille_code=900,
            article=article.nomenclature,
            qte=Decimal("1.500"),
            date_consommation=date(2026, 1, 1),
        )
    )
    db_session.commit()

    response = client.get("/api/v1/data-availability")

    assert response.status_code == 200
    assert response.json() == {
        "articles_count": 1,
        "consommations_count": 1,
        "has_articles": True,
        "has_consommations": True,
    }
