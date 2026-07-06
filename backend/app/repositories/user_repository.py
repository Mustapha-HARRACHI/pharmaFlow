from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.models.user import User
from app.core.roles import (
    LEGACY_ADMIN,
    LEGACY_ASSISTANT,
    LEGACY_CHEF_SERVICE,
    ADMIN_SI,
    PHARMACIEN_HOSPITALIER,
    PREPARATEUR,
    RESPONSABLE_LOGISTIQUE,
)


def get_by_id(db: Session, id_user: int) -> User | None:
    return db.scalar(select(User).where(User.id_user == id_user))


def get_by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username))


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def get_by_identifier(db: Session, identifier: str) -> User | None:
    statement = select(User).where(
        or_(
            User.username == identifier,
            User.email == identifier,
        )
    )
    return db.scalar(statement)


def list_all(db: Session) -> list[User]:
    role_order = case(
        (User.role.in_([ADMIN_SI, LEGACY_ADMIN]), 1),
        (User.role.in_([PHARMACIEN_HOSPITALIER, LEGACY_CHEF_SERVICE]), 2),
        (User.role.in_([PREPARATEUR, LEGACY_ASSISTANT]), 3),
        (User.role == RESPONSABLE_LOGISTIQUE, 4),
        else_=4,
    )
    statement = select(User).order_by(role_order, User.username)
    return list(db.scalars(statement))


def count_by_role(db: Session, role: str) -> int:
    statement = select(func.count()).select_from(User).where(User.role == role)
    return int(db.scalar(statement) or 0)


def create(
    db: Session,
    *,
    username: str,
    email: str,
    role: str,
    hashed_password: str,
) -> User:
    user = User(
        username=username,
        email=email,
        role=role,
        hashed_password=hashed_password,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def save(db: Session, user: User) -> User:
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def deactivate(db: Session, user: User) -> User:
    user.is_active = False
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def update_last_login(db: Session, user: User) -> User:
    user.derniere_connexion = datetime.now(timezone.utc)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
