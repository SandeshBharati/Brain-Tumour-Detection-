"""Alembic environment: connects to the database and knows the models."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

import db_models  # noqa: F401  (registers every table on Base.metadata)
from database import DATABASE_URL, Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# A script (e.g. for the test database) may pass another address in
# config.attributes["database_url"]; otherwise DATABASE_URL from .env is used.
database_url = config.attributes.get("database_url", DATABASE_URL)


def run_migrations_offline() -> None:
    """Write SQL to the screen instead of running it (alembic upgrade --sql)."""
    context.configure(url=database_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():  # each run is one transaction: all or nothing
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
