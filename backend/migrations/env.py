"""Connects Alembic to our models and settings."""

from alembic import context
from sqlalchemy import Connection

from app.db.session import get_engine
from app.models import Base


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


# Tests pass their own connection so they never touch the development database.
test_connection = context.config.attributes.get("connection")
if test_connection is not None:
    run_migrations(test_connection)
else:
    with get_engine().connect() as connection:
        run_migrations(connection)
