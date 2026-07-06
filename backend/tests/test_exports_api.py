from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models import Article, ArticleRisk, AtcCode, Base, Commercial, Consommation, Depot, Prevision, Therapy, User
from app.services.export_service import MODEL_HEADER_FILL, MODEL_HEADERS, MODEL_SHEET_TITLE


@pytest.fixture()
def export_session_factory() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    with session_factory() as db:
        _seed_export_data(db)

    try:
        yield session_factory
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def export_client(
    export_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        with export_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)


def _seed_export_data(db: Session) -> None:
    users = [
        User(
            id_user=1,
            username="export_admin",
            email="export-admin@pharmaflow.local",
            role="admin_si",
            hashed_password=get_password_hash("password"),
        ),
        User(
            id_user=2,
            username="export_pharmacien",
            email="export-pharmacien@pharmaflow.local",
            role="pharmacien_hospitalier",
            hashed_password=get_password_hash("password"),
        ),
        User(
            id_user=3,
            username="export_preparateur",
            email="export-preparateur@pharmaflow.local",
            role="preparateur",
            hashed_password=get_password_hash("password"),
        ),
        User(
            id_user=4,
            username="export_logistique",
            email="export-logistique@pharmaflow.local",
            role="responsable_logistique",
            hashed_password=get_password_hash("password"),
        ),
    ]
    db.add_all(users)
    depot = Depot(code_depot=900001, depot="EXPORT DEPOT")
    db.add(depot)
    therapy = Therapy(niveau_2="N02", classe="Analgésiques")
    db.add(therapy)
    db.add(AtcCode(atc="N02BE01", dci="PARACETAMOL", niveau_2="N02"))
    article = Article(
        id_article=1001,
        dci="PARACETAMOL",
        nomenclature="EXPORT PARACETAMOL",
        famille_code=900,
        description="Description export",
        atc_code="N02BE01",
        therapy_class="Analgésiques",
        abc_class="B",
        classification_updated_at=datetime.now(timezone.utc),
        chaine_froid=False,
        active=True,
    )
    db.add(article)
    db.flush()
    db.add(
        Commercial(
            idarticulo=900001,
            articulo="EXPORT PARACETAMOL COMMERCIAL",
            stock=10,
            prix=Decimal("12.5000"),
            lot="LOT-EXPORT",
            date_peremption=date(2026, 6, 30),
            code_depot=depot.code_depot,
            id_article=article.id_article,
        )
    )
    db.add(
        Commercial(
            idarticulo=900002,
            articulo="EXPORT PARACETAMOL COMMERCIAL 2",
            stock=20,
            prix=Decimal("17.5000"),
            lot="LOT-SECOND",
            date_peremption=date(2026, 7, 31),
            code_depot=depot.code_depot,
            id_article=article.id_article,
        )
    )
    for index, week_start in enumerate([
        date(2026, 4, 29),
        date(2026, 5, 6),
    ]):
        db.add(
            Prevision(
                id_article=article.id_article,
                week_start=week_start,
                week_end=date(2026, 5, 5 + (index * 7)),
                qte_prevue=Decimal("5.000"),
                model_name="pytest-model",
                classe="smooth",
                history_until_week_end=date(2026, 4, 28),
                source_consumption_count=6,
                source_consumption_total_qte=Decimal("18.000"),
                stock_securite=Decimal("2.000"),
                point_cmd=Decimal("8.000"),
            )
        )
    db.add(
        ArticleRisk(
            id_article=article.id_article,
            nomenclature=article.nomenclature,
            famille_code=article.famille_code,
            stock_total=Decimal("30.000"),
            prevision_qte=Decimal("42.000"),
            manque_qte=Decimal("12.000"),
            nearest_expiry_date=date(2026, 6, 30),
            risk_expiration_percentage=Decimal("37.500"),
            shortage_level="Moyen",
            shortage_rank=2,
            safety_stock=Decimal("2.000"),
            reorder_point=Decimal("8.000"),
            reference_date=date(2026, 4, 29),
            coverage_version="pytest",
        )
    )
    for index in range(6):
        consumption_date = date(2026, 3, 1) + timedelta(weeks=index)
        db.add(
            Consommation(
                famille_code=article.famille_code,
                article=article.nomenclature,
                qte=Decimal("3.000"),
                date_consommation=consumption_date,
            )
        )
    db.commit()


def _headers_for_user(user_id: int) -> dict[str, str]:
    token = create_access_token(subject=str(user_id))
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("user_id", [1, 2])
def test_authorized_roles_can_download_database_xlsx(
    export_client: TestClient,
    user_id: int,
) -> None:
    response = export_client.get(
        "/api/v1/exports/database-xlsx",
        headers=_headers_for_user(user_id),
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(BytesIO(response.content))
    assert workbook.sheetnames[0] == MODEL_SHEET_TITLE


@pytest.mark.parametrize("user_id", [3, 4])
def test_unauthorized_roles_cannot_download_database_xlsx(
    export_client: TestClient,
    user_id: int,
) -> None:
    response = export_client.get(
        "/api/v1/exports/database-xlsx",
        headers=_headers_for_user(user_id),
    )

    assert response.status_code == 403


def test_database_xlsx_contains_model_and_database_sheets(export_client: TestClient) -> None:
    response = export_client.get(
        "/api/v1/exports/database-xlsx",
        headers=_headers_for_user(1),
    )

    workbook = load_workbook(BytesIO(response.content))
    assert workbook.sheetnames[0] == MODEL_SHEET_TITLE
    assert {"articles", "commercials", "consommations", "previsions", "users", "audit_logs"}.issubset(
        set(workbook.sheetnames)
    )


def test_database_xlsx_users_sheet_excludes_password_hash(export_client: TestClient) -> None:
    response = export_client.get(
        "/api/v1/exports/database-xlsx",
        headers=_headers_for_user(1),
    )

    workbook = load_workbook(BytesIO(response.content))
    users_sheet = workbook["users"]
    headers = [cell.value for cell in users_sheet[1]]
    assert "hashed_password" not in headers
    assert all("password" not in str(header).lower() for header in headers)


def test_database_xlsx_excludes_sensitive_columns_from_all_table_sheets(
    export_client: TestClient,
) -> None:
    response = export_client.get(
        "/api/v1/exports/database-xlsx",
        headers=_headers_for_user(1),
    )

    workbook = load_workbook(BytesIO(response.content), read_only=True)
    sensitive_markers = ("password", "hash", "token", "secret", "hashed_password")
    for sheet_name in workbook.sheetnames[1:]:
        headers = [
            str(cell.value or "").lower()
            for cell in next(workbook[sheet_name].iter_rows(min_row=1, max_row=1))
        ]
        assert all(
            marker not in header
            for header in headers
            for marker in sensitive_markers
        )


def test_database_xlsx_model_sheet_contains_expected_columns_and_values(
    export_client: TestClient,
) -> None:
    response = export_client.get(
        "/api/v1/exports/database-xlsx",
        headers=_headers_for_user(1),
    )

    workbook = load_workbook(BytesIO(response.content), data_only=True)
    sheet = workbook[MODEL_SHEET_TITLE]
    assert [cell.value for cell in sheet[1]] == MODEL_HEADERS
    assert "Forecasting Models" not in [cell.value for cell in sheet[1]]
    assert "Risk Shortage" in [cell.value for cell in sheet[1]]
    values = [cell.value for cell in sheet[2]]
    assert values[0] == "LOT-EXPORT; LOT-SECOND"
    assert values[1] == "N02BE01"
    assert values[2] == 900
    assert values[3] == "B"
    assert values[4] == "EXPORT PARACETAMOL"
    assert values[6] == 18
    assert values[7] == 42
    assert values[8] == 15
    assert values[11] == 37.5
    assert values[12] == "Moyen"
    assert values[13] == "Description export"


def test_database_xlsx_model_sheet_keeps_template_essential_format(
    export_client: TestClient,
) -> None:
    response = export_client.get(
        "/api/v1/exports/database-xlsx",
        headers=_headers_for_user(1),
    )

    workbook = load_workbook(BytesIO(response.content), data_only=True)
    sheet = workbook[MODEL_SHEET_TITLE]
    assert sheet.row_dimensions[1].height == 58
    assert sheet["A1"].fill.fgColor.rgb == MODEL_HEADER_FILL
    assert sheet["A1"].font.bold is True
    assert sheet["A1"].alignment.horizontal == "center"
    assert sheet.column_dimensions["E"].width == pytest.approx(42.9083333333333)
    assert sheet.column_dimensions["N"].width == 46
    assert sheet["G1"].number_format == "#,##0"
    assert sheet["I1"].number_format == "#,##0.00"
