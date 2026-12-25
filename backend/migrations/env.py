"""Alembic environment.

The URL comes from the application settings (or -x db_url=...), so migrations
and the running app always agree on the same database. Importing app.models
registers every table on Base.metadata - without it autogenerate would see an
empty schema.
"""
from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.config import settings
from app.database import Base

# noqa: F401 - imported for the side effect of registering all tables
import app.models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

args = context.get_x_argument(as_dictionary=True)
override = config.get_main_option("db_url") or args.get("db_url")
if override:
    config.set_main_option("sqlalchemy.url", override.replace("%", "%%"))

target_metadata = Base.metadata


def _url() -> str:
    return override or settings.DATABASE_URL


def run_migrations_offline() -> None:
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # Prefer a fresh engine built from the URL so that we never share a pool with the app.
    from sqlalchemy import create_engine

    connectable = create_engine(_url(), poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
            # SQLite cannot ALTER a column type / drop a constraint, so for SQLite
            # autogenerate we render batch (create-copy-drop-swap) operations.
            render_as_batch=connection.dialect.name == "sqlite",
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()