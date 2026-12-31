"""Database engine and per-request session."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    """One engine (connection pool) for the whole application."""
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,  # replace connections that died while idle
        connect_args={"connect_timeout": 10},
    )


def get_db() -> Iterator[Session]:
    """FastAPI dependency: open a session for a request and always close it."""
    with Session(get_engine()) as session:
        yield session
