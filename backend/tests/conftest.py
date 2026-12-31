"""Shared fixtures. Database tests use a temporary database, never the development one."""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.limits import ALL as ALL_LIMITS
from app.schemas.user import UserCreate
from app.services.users import register_user

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def fresh_limits():
    for limit in ALL_LIMITS:
        limit.clear()


def alembic_config(connection) -> Config:
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["connection"] = connection
    return config


@pytest.fixture(scope="session")
def test_engine():
    """Create an empty database, build it with the real migrations, then drop it."""
    url = get_settings().database_url
    # The process ID lets several test runs work at the same time.
    name = f"travelsync_test_{os.getpid()}"
    admin = create_engine(url, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 3})
    with admin.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {name}"))
    engine = create_engine(url.set(database=name))
    try:
        with engine.connect() as connection:
            command.upgrade(alembic_config(connection), "head")
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
        admin.dispose()


@pytest.fixture
def db(test_engine):
    """A session whose changes are undone after each test, even if the code commits."""
    with test_engine.connect() as connection:
        transaction = connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def make_user(db):
    def _make_user(name: str):
        data = UserCreate(name=name, email=f"{name}@example.com", password="password123")
        return register_user(db, data)

    return _make_user
