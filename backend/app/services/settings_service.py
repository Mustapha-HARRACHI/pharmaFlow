from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal

from sqlalchemy.orm import Session

from app.models.application_setting import ApplicationSetting
from app.models.user import User
from app.repositories import settings_repository
from app.schemas.settings import (
    AppConfiguration,
    AppConfigurationUpdate,
    ConfigurationUpdatedBy,
)


SettingValueType = Literal["integer", "string"]


@dataclass(frozen=True)
class SettingDefinition:
    default: int | str
    value_type: SettingValueType
    description: str


SETTING_DEFINITIONS: dict[str, SettingDefinition] = {
    "forecastable_family_code": SettingDefinition(
        default=900,
        value_type="integer",
        description="Code de la famille d'articles prévisionnable.",
    ),
    "forecastable_family_label": SettingDefinition(
        default="Médicaments",
        value_type="string",
        description="Libellé de la famille d'articles prévisionnable.",
    ),
    "expiry_critical_percentage": SettingDefinition(
        default=70,
        value_type="integer",
        description="Pourcentage indiquant un niveau critique de péremption.",
    ),
    "near_expiry_horizon_days": SettingDefinition(
        default=30,
        value_type="integer",
        description="Horizon en jours utilisé pour qualifier une péremption proche.",
    ),
    "default_forecast_horizon_weeks": SettingDefinition(
        default=12,
        value_type="integer",
        description="Horizon de prévision par défaut en semaines.",
    ),
    "dashboard_priority_limit": SettingDefinition(
        default=5,
        value_type="integer",
        description="Nombre d'articles prioritaires à présenter au tableau de bord.",
    ),
    "notification_priority_limit": SettingDefinition(
        default=15,
        value_type="integer",
        description="Nombre maximal de notifications prioritaires.",
    ),
}


def get_configuration(db: Session) -> AppConfiguration:
    _ensure_default_settings(db)
    return _build_configuration(settings_repository.list_all(db))


def update_configuration(
    db: Session,
    *,
    payload: AppConfigurationUpdate,
    current_user: User,
) -> AppConfiguration:
    _ensure_default_settings(db)
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)

    if changes:
        stored_settings = settings_repository.get_by_keys(db, changes.keys())
        update_time = datetime.now(timezone.utc)
        for key, value in changes.items():
            stored_settings[key].value = value
        settings_repository.save_updates(
            db,
            stored_settings.values(),
            updated_at=update_time,
            updated_by_user_id=current_user.id_user,
        )

    return _build_configuration(settings_repository.list_all(db))


def _ensure_default_settings(db: Session) -> None:
    existing = settings_repository.get_by_keys(db, SETTING_DEFINITIONS)
    missing = [
        ApplicationSetting(
            key=key,
            value=definition.default,
            value_type=definition.value_type,
            description=definition.description,
        )
        for key, definition in SETTING_DEFINITIONS.items()
        if key not in existing
    ]
    if missing:
        settings_repository.add_missing(db, missing)


def _build_configuration(
    settings: list[ApplicationSetting],
) -> AppConfiguration:
    allowed_settings = {
        setting.key: setting
        for setting in settings
        if setting.key in SETTING_DEFINITIONS
    }
    latest_setting = max(
        allowed_settings.values(),
        key=lambda setting: _as_utc(setting.updated_at),
        default=None,
    )
    values: dict[str, Any] = {
        key: allowed_settings[key].value
        for key in SETTING_DEFINITIONS
    }
    updated_by = None
    if latest_setting is not None and latest_setting.updated_by is not None:
        updated_by = ConfigurationUpdatedBy(
            id_user=latest_setting.updated_by.id_user,
            username=latest_setting.updated_by.username,
        )

    return AppConfiguration(
        **values,
        updated_at=latest_setting.updated_at if latest_setting else None,
        updated_by=updated_by,
    )


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
