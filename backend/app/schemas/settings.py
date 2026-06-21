from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ConfigurationUpdatedBy(BaseModel):
    id_user: int
    username: str


class AppConfiguration(BaseModel):
    forecastable_family_code: int
    forecastable_family_label: str
    expiry_critical_percentage: int
    near_expiry_horizon_days: int
    default_forecast_horizon_weeks: int
    dashboard_priority_limit: int
    notification_priority_limit: int
    updated_at: datetime | None = None
    updated_by: ConfigurationUpdatedBy | None = None


class AppConfigurationUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    forecastable_family_code: int | None = Field(
        default=None,
        gt=0,
        strict=True,
    )
    forecastable_family_label: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
    )
    expiry_critical_percentage: int | None = Field(
        default=None,
        ge=1,
        le=100,
        strict=True,
    )
    near_expiry_horizon_days: int | None = Field(
        default=None,
        ge=1,
        le=365,
        strict=True,
    )
    default_forecast_horizon_weeks: int | None = Field(
        default=None,
        ge=1,
        le=52,
        strict=True,
    )
    dashboard_priority_limit: int | None = Field(
        default=None,
        ge=1,
        le=50,
        strict=True,
    )
    notification_priority_limit: int | None = Field(
        default=None,
        ge=1,
        le=50,
        strict=True,
    )

    @model_validator(mode="after")
    def reject_explicit_nulls(self) -> "AppConfigurationUpdate":
        null_fields = [
            field_name
            for field_name in self.model_fields_set
            if getattr(self, field_name) is None
        ]
        if null_fields:
            raise ValueError("Les valeurs de configuration ne peuvent pas être nulles.")
        return self
