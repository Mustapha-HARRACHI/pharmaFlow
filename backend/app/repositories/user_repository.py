from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.user import User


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


def update_last_login(db: Session, user: User) -> User:
    user.derniere_connexion = datetime.now(timezone.utc)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
