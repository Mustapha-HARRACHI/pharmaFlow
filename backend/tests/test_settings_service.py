from __future__ import annotations

from collections.abc import Generator

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import get_password_hash
from app.models import ApplicationSetting, Base, User
from app.schemas.settings import AppConfigurationUpdate
from app.services import settings_service


@pytest.fixture()
def db() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        yield session
    Base.metadata.drop_all(engine)
    engine.dispose()


def add_admin(db: Session) -> User:
    user = User(
        id_user=1,
        username="admin_principal",
        email="admin@pharmaflow.local",
        role="admin",
        hashed_password=get_password_hash("AdminPassword123!"),
    )
    db.add(user)
    db.commit()
    return user


def test_get_configuration_creates_all_default_settings(db: Session) -> None:
    configuration = settings_service.get_configuration(db)

    assert configuration.forecastable_family_code == 900
    assert configuration.forecastable_family_label == "Médicaments"
    assert configuration.expiry_critical_percentage == 70
    assert configuration.near_expiry_horizon_days == 30
    assert configuration.default_forecast_horizon_weeks == 12
    assert configuration.dashboard_priority_limit == 5
    assert configuration.notification_priority_limit == 15
    assert configuration.updated_at is not None
    assert configuration.updated_by is None

    stored = list(db.scalars(select(ApplicationSetting)))
    assert len(stored) == len(settings_service.SETTING_DEFINITIONS)
    assert {setting.key for setting in stored} == set(
        settings_service.SETTING_DEFINITIONS
    )
    assert all(setting.updated_by_user_id is None for setting in stored)


def test_update_configuration_changes_only_supplied_values_and_tracks_admin(
    db: Session,
) -> None:
    admin = add_admin(db)
    before = settings_service.get_configuration(db)

    updated = settings_service.update_configuration(
        db,
        payload=AppConfigurationUpdate(
            near_expiry_horizon_days=45,
            dashboard_priority_limit=10,
        ),
        current_user=admin,
    )

    assert updated.near_expiry_horizon_days == 45
    assert updated.dashboard_priority_limit == 10
    assert (
        updated.expiry_critical_percentage
        == before.expiry_critical_percentage
    )
    assert updated.updated_at is not None
    assert updated.updated_by is not None
    assert updated.updated_by.id_user == admin.id_user
    assert updated.updated_by.username == admin.username

    stored = settings_service.get_configuration(db)
    assert stored.near_expiry_horizon_days == 45
    assert stored.dashboard_priority_limit == 10
    assert stored.updated_by is not None
    assert stored.updated_by.username == admin.username


def test_configuration_response_is_fixed_and_excludes_unrelated_rows(
    db: Session,
) -> None:
    db.add(
        ApplicationSetting(
            key="internal_secret",
            value="must-not-leak",
            value_type="string",
            description="Unrelated row",
        )
    )
    db.commit()

    payload = settings_service.get_configuration(db).model_dump()

    assert "internal_secret" not in payload
    assert set(payload) == {
        *settings_service.SETTING_DEFINITIONS.keys(),
        "updated_at",
        "updated_by",
    }
