"""
Alembic migration environment.

The database URL comes from BotConfig (your .env), and the models from bot.database.models.
Migrations can run from the command line (`alembic upgrade head`) or on bot startup
(DATABASE_MIGRATIONS=true), in which case the bot passes its own connection.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

import asyncio
from logging.config import fileConfig
from pathlib import Path
from typing import Any, Literal

from alembic import context
from sqlalchemy import make_url, pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from bot.core.config import BotConfig
from bot.database.models import Base, UTCDateTime

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Connection passed by the bot when running migrations on startup (see bot/database/manager.py)
connection: Connection | None = config.attributes.get("connection")

# Set up logging from alembic.ini, but only when run from the command line,
# otherwise it would replace the bot's logging configuration
if config.config_file_name is not None and connection is None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Models' MetaData object for 'autogenerate' support.
# New models are picked up automatically, as long as they're imported in bot.database.models.
target_metadata = Base.metadata


def get_url() -> str:
    """Get the database URL from the bot configuration."""
    return config.get_main_option("sqlalchemy.url") or BotConfig().database_url


def render_item(type_: str, obj: Any, autogen_context: Any) -> str | Literal[False]:
    """Write custom column types as plain SQLAlchemy types, so migrations don't depend on the bot's code."""
    if type_ == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime(timezone=True)"
    return False


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
        render_item=render_item,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        # SQLite can't alter columns, batch mode recreates the table instead
        render_as_batch=connection.dialect.name == "sqlite",
        render_item=render_item,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """In this scenario we need to create an Engine
    and associate a connection with the context.

    """

    url = make_url(get_url())
    if url.get_backend_name() == "sqlite" and url.database and url.database != ":memory:":
        # SQLite won't create missing folders for the database file
        Path(url.database).parent.mkdir(parents=True, exist_ok=True)

    connectable = create_async_engine(url, poolclass=pool.NullPool)

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    if connection is not None:
        do_run_migrations(connection)
    else:
        asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
