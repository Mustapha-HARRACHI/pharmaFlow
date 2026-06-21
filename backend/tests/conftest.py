from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models import Article, AuditLog, Commercial, Consommation, User


TEST_AUTH_USERNAME = "admin_principal"
TEST_AUTH_PASSWORD = "pytest-auth-password"


@pytest.fixture()
def client(auth_headers: dict[str, str]) -> Generator[TestClient, None, None]:
    with TestClient(app, headers=auth_headers) as test_client:
        yield test_client


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def auth_user(db_session: Session) -> User:
    user = db_session.scalar(
        select(User).where(User.username == TEST_AUTH_USERNAME)
    )
    if user is not None:
        return user

    user = User(
        username=TEST_AUTH_USERNAME,
        role="admin",
        email="pytest-auth@pharmaflow.local",
        hashed_password=get_password_hash(TEST_AUTH_PASSWORD),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def auth_headers(auth_user: User) -> dict[str, str]:
    token = create_access_token(subject=str(auth_user.id_user))
    return {"Authorization": f"Bearer {token}"}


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
