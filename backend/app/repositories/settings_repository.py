from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.application_setting import ApplicationSetting


def list_all(db: Session) -> list[ApplicationSetting]:
    statement = (
        select(ApplicationSetting)
        .options(selectinload(ApplicationSetting.updated_by))
        .order_by(ApplicationSetting.id_setting)
    )
    return list(db.scalars(statement))


def get_by_keys(
    db: Session,
    keys: Iterable[str],
) -> dict[str, ApplicationSetting]:
    statement = select(ApplicationSetting).where(
        ApplicationSetting.key.in_(tuple(keys))
    )
    return {setting.key: setting for setting in db.scalars(statement)}


def add_missing(
    db: Session,
    settings: Iterable[ApplicationSetting],
) -> None:
    db.add_all(list(settings))
    db.commit()


def save_updates(
    db: Session,
    settings: Iterable[ApplicationSetting],
    *,
    updated_at: datetime,
    updated_by_user_id: int,
) -> None:
    for setting in settings:
        setting.updated_at = updated_at
        setting.updated_by_user_id = updated_by_user_id
        db.add(setting)
    db.commit()
