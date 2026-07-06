from __future__ import annotations

from collections.abc import Generator

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import get_password_hash, verify_password
from app.models import AuditLog, Base, User
from app.schemas.users import UserCreate, UserUpdate
from app.services import user_service


@pytest.fixture()
def session_factory() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def db(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    with session_factory() as session:
        yield session


def add_user(
    db: Session,
    *,
    id_user: int,
    username: str,
    role: str,
    email: str,
) -> User:
    user = User(
        id_user=id_user,
        username=username,
        role=role,
        email=email,
        hashed_password=get_password_hash("ExistingPassword123!"),
    )
    db.add(user)
    db.commit()
    return user


def test_list_users_orders_roles_and_returns_safe_fields(db: Session) -> None:
    add_user(
        db,
        id_user=1,
        username="assistant_z",
        role="assistant",
        email="assistant-z@pharmaflow.local",
    )
    add_user(
        db,
        id_user=2,
        username="admin_b",
        role="admin",
        email="admin-b@pharmaflow.local",
    )
    add_user(
        db,
        id_user=3,
        username="chef_a",
        role="chef_service",
        email="chef-a@pharmaflow.local",
    )

    users = user_service.list_users(db)

    assert [user.username for user in users] == [
        "admin_b",
        "chef_a",
        "assistant_z",
    ]
    assert all("hashed_password" not in user.model_dump() for user in users)


def test_create_user_hashes_password_and_rejects_duplicates(db: Session) -> None:
    admin = add_user(
        db,
        id_user=1,
        username="admin",
        role="admin",
        email="admin@pharmaflow.local",
    )
    password = "StrongPassword123!"
    created = user_service.create_user(
        db,
        UserCreate(
            username="new_user",
            email="new.user@pharmaflow.local",
            role="assistant",
            password=password,
        ),
        current_user=admin,
    )

    stored = db.scalar(select(User).where(User.id_user == created.id_user))
    assert stored is not None
    assert created.role == "preparateur"
    assert stored.role == "preparateur"
    assert stored.hashed_password != password
    assert verify_password(password, stored.hashed_password)
    assert "hashed_password" not in created.model_dump()

    with pytest.raises(user_service.UserConflictError):
        user_service.create_user(
            db,
            UserCreate(
                username="new_user",
                email="different@pharmaflow.local",
                role="assistant",
                password=password,
            ),
            current_user=admin,
        )
    with pytest.raises(user_service.UserConflictError):
        user_service.create_user(
            db,
            UserCreate(
                username="different_user",
                email="new.user@pharmaflow.local",
                role="chef_service",
                password=password,
            ),
            current_user=admin,
        )
    with pytest.raises(user_service.UserPermissionError):
        user_service.create_user(
            db,
            UserCreate(
                username="new_admin",
                email="new.admin@pharmaflow.local",
                role="admin_si",
                password=password,
            ),
            current_user=admin,
        )


def test_update_user_changes_email_role_and_optional_password(db: Session) -> None:
    admin = add_user(
        db,
        id_user=1,
        username="admin",
        role="admin",
        email="admin@pharmaflow.local",
    )
    target = add_user(
        db,
        id_user=2,
        username="target",
        role="assistant",
        email="target@pharmaflow.local",
    )
    old_hash = target.hashed_password

    updated = user_service.update_user(
        db,
        id_user=target.id_user,
        payload=UserUpdate(
            email="target.updated@pharmaflow.local",
            role="chef_service",
        ),
        current_user=admin,
    )

    assert updated.email == "target.updated@pharmaflow.local"
    assert updated.role == "pharmacien_hospitalier"
    assert target.hashed_password == old_hash

    password = "UpdatedPassword123!"
    user_service.update_user(
        db,
        id_user=target.id_user,
        payload=UserUpdate(password=password),
        current_user=admin,
    )
    assert target.hashed_password != password
    assert verify_password(password, target.hashed_password)


def test_update_rejects_duplicate_email_and_last_admin_demotion(
    db: Session,
) -> None:
    admin = add_user(
        db,
        id_user=1,
        username="admin",
        role="admin",
        email="admin@pharmaflow.local",
    )
    target = add_user(
        db,
        id_user=2,
        username="target",
        role="assistant",
        email="target@pharmaflow.local",
    )

    with pytest.raises(user_service.UserConflictError):
        user_service.update_user(
            db,
            id_user=target.id_user,
            payload=UserUpdate(email=admin.email),
            current_user=admin,
        )
    with pytest.raises(user_service.UserConflictError):
        user_service.update_user(
            db,
            id_user=admin.id_user,
            payload=UserUpdate(role="assistant"),
            current_user=admin,
        )


def test_delete_preserves_audit_log_and_enforces_admin_guards(
    db: Session,
) -> None:
    admin = add_user(
        db,
        id_user=1,
        username="admin",
        role="admin",
        email="admin@pharmaflow.local",
    )
    target = add_user(
        db,
        id_user=2,
        username="target",
        role="assistant",
        email="target@pharmaflow.local",
    )
    audit_log = AuditLog(id_user=target.id_user, action="user service test")
    db.add(audit_log)
    db.commit()
    audit_id = audit_log.id_audit

    with pytest.raises(user_service.UserConflictError):
        user_service.delete_user(
            db,
            id_user=admin.id_user,
            current_user=admin,
        )

    user_service.delete_user(
        db,
        id_user=target.id_user,
        current_user=admin,
    )

    deactivated_user = db.get(User, target.id_user)
    assert deactivated_user is not None
    assert deactivated_user.is_active is False
    preserved_log = db.get(AuditLog, audit_id)
    assert preserved_log is not None
    assert preserved_log.id_user == target.id_user


def test_delete_rejects_last_admin_and_missing_user(db: Session) -> None:
    last_admin = add_user(
        db,
        id_user=1,
        username="last_admin",
        role="admin",
        email="last-admin@pharmaflow.local",
    )
    external_admin = User(
        id_user=999,
        username="external_admin",
        role="admin",
        email="external-admin@pharmaflow.local",
    )

    with pytest.raises(user_service.UserConflictError):
        user_service.delete_user(
            db,
            id_user=last_admin.id_user,
            current_user=external_admin,
        )
    with pytest.raises(user_service.UserNotFoundError):
        user_service.delete_user(
            db,
            id_user=404,
            current_user=external_admin,
        )
