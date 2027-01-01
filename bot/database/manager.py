"""
Database manager for handling connections and operations.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/vhjan
"""

from __future__ import annotations

import logging
from argparse import Namespace
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar

from sqlalchemy import Connection, delete, event, inspect, make_url, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import make_transient

from bot.database.models import Base, CommandLog, ErrorLog

if TYPE_CHECKING:
    from bot.core.config import BotConfig

T = TypeVar("T", bound=Base)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = PROJECT_ROOT / "alembic.ini"


def run_migrations(connection: Connection, revision: str = "head", x_arguments: list[str] | None = None) -> None:
    """
    Upgrade the database to the given Alembic revision using an existing connection.

    Args:
        connection: Synchronous connection (use `AsyncConnection.run_sync`)
        revision: Target revision (default: latest)
        x_arguments: Extra arguments for the migrations, like `alembic -x name=value`
    """
    from alembic import command
    from alembic.config import Config

    alembic_config = Config(ALEMBIC_INI, cmd_opts=Namespace(x=x_arguments))
    alembic_config.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    # Picked up by migrations/env.py, so it reuses this connection instead of creating its own engine
    alembic_config.attributes["connection"] = connection
    command.upgrade(alembic_config, revision)


def _configure_sqlite(dbapi_connection: Any, _connection_record: Any) -> None:
    """Set the SQLite options that have to be enabled for every new connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")  # Off by default: foreign keys would be ignored
    cursor.execute("PRAGMA journal_mode = WAL")  # Allows reading while another connection is writing
    cursor.close()


class DatabaseManager:
    """Manages database connections and operations."""

    def __init__(self, config: BotConfig, logger: logging.Logger):
        """
        Initialize the database manager.

        Args:
            config: Bot configuration
            logger: Bot logger
        """
        self.config = config
        self.logger = logger
        self.engine: AsyncEngine | None = None
        self.session_factory: async_sessionmaker[AsyncSession] | None = None

    async def initialize(self) -> None:
        """Initialize database connection and create tables (or run migrations)."""
        self.logger.info(f"Initializing database: {self.config.database_type.value}")

        url = make_url(self.config.database_url)
        is_sqlite = url.get_backend_name() == "sqlite"
        engine_kwargs: dict[str, Any] = {"pool_pre_ping": True}

        if is_sqlite:
            # SQLite won't create missing folders for the database file
            if url.database and url.database != ":memory:":
                Path(url.database).parent.mkdir(parents=True, exist_ok=True)
        else:
            engine_kwargs.update(pool_size=10, max_overflow=20)

        # Create async engine
        self.engine = create_async_engine(url, **engine_kwargs)
        if is_sqlite:
            event.listen(self.engine.sync_engine, "connect", _configure_sqlite)

        # Create session factory
        self.session_factory = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)

        if self.config.database_migrations:
            self.logger.info("Running database migrations...")
            await self._run_migrations(is_sqlite)
        else:
            # Only creates missing tables, it won't alter existing ones (use migrations for that)
            async with self.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

        self.logger.info("Database initialized successfully")

    async def _run_migrations(self, is_sqlite: bool) -> None:
        """
        Upgrade the database to the latest Alembic revision.

        Altering a table on SQLite means recreating it. With foreign keys enabled, dropping the old table would
        also delete the rows referencing it (ON DELETE CASCADE), so they're disabled while migrating.
        """
        assert self.engine is not None
        async with self.engine.connect() as conn:
            if is_sqlite:
                await conn.exec_driver_sql("PRAGMA foreign_keys = OFF")
                await conn.commit()  # The pragma does nothing inside a transaction
            try:
                await conn.run_sync(run_migrations)
                await conn.commit()
            finally:
                if is_sqlite:
                    await conn.rollback()
                    await conn.exec_driver_sql("PRAGMA foreign_keys = ON")

    async def close(self) -> None:
        """Close database connection."""
        if self.engine:
            await self.engine.dispose()
            self.logger.info("Database connection closed")

    def get_session(self) -> AsyncSession:
        """
        Get a new database session.

        Returns:
            AsyncSession for database operations

        Raises:
            RuntimeError: If database is not initialized
        """
        if not self.session_factory:
            raise RuntimeError("Database not initialized. Call initialize() first.")
        return self.session_factory()

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """
        Open a session that commits when the block ends, or rolls back if an exception is raised.

        Use this for multiple operations that should succeed or fail together:

            async with bot.db.session() as session:
                session.add(a)
                session.add(b)

        Yields:
            AsyncSession for database operations
        """
        async with self.get_session() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def get(self, model: type[T], id_value: Any, id_column: str | None = None) -> T | None:
        """
        Get a single record by primary key, or by another unique column.

        Args:
            model: SQLAlchemy model class
            id_value: Value to search for
            id_column: Name of the column to search in (default: the primary key)

        Returns:
            Model instance or None if not found
        """
        async with self.get_session() as session:
            if id_column is None:
                return await session.get(model, id_value)
            stmt = select(model).where(getattr(model, id_column) == id_value)
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def create(self, instance: T) -> T:
        """
        Create a new record.

        Args:
            instance: Model instance to create

        Returns:
            Created model instance with updated fields
        """
        async with self.get_session() as session:
            session.add(instance)
            await session.commit()
            await session.refresh(instance)
            return instance

    async def update(self, instance: T) -> T:
        """
        Update a record, or insert it if no record with the same primary key exists yet.

        Only writes the attributes you changed, so changes that were made to the other columns in the meantime
        are kept.

        Args:
            instance: Model instance to update, either returned by this manager or newly created

        Returns:
            Updated model instance (the same object, unless you passed a newly created one)
        """
        async with self.get_session() as session:
            state = inspect(instance)
            if state.identity is None:
                # New object: look up the record by primary key, and insert it if it doesn't exist
                instance = await session.merge(instance)
            else:
                primary_key = state.mapper.primary_key
                conditions = [column == value for column, value in zip(primary_key, state.identity, strict=True)]
                if (await session.execute(select(*primary_key).where(*conditions))).first() is None:
                    make_transient(instance)  # Deleted in the meantime, so insert it again
                session.add(instance)
            await session.commit()
            await session.refresh(instance)
            return instance

    async def delete(self, instance: T) -> None:
        """
        Delete a record. Does nothing if it's already deleted.

        Args:
            instance: Model instance to delete
        """
        async with self.session() as session:
            # Load it first, the instance usually comes from another (closed) session
            primary_key = inspect(instance).mapper.primary_key_from_instance(instance)
            current = await session.get(type(instance), tuple(primary_key))
            if current is not None:
                await session.delete(current)

    async def get_all(self, model: type[T], limit: int | None = None) -> list[T]:
        """
        Get all records of a model.

        Args:
            model: SQLAlchemy model class
            limit: Optional limit on number of records

        Returns:
            List of model instances
        """
        async with self.get_session() as session:
            stmt = select(model)
            if limit is not None:
                stmt = stmt.limit(limit)
            result = await session.execute(stmt)
            return list(result.scalars().all())

    async def delete_logs_before(self, before: datetime) -> int:
        """
        Delete old command and error logs.

        Args:
            before: Delete everything logged before this (timezone-aware) time

        Returns:
            Number of deleted records
        """
        deleted = 0
        async with self.session() as session:
            for model in (CommandLog, ErrorLog):
                result = await session.execute(delete(model).where(model.timestamp < before))
                deleted += result.rowcount
        return deleted

    async def execute_raw(self, query: str, params: dict | None = None) -> list[Any]:
        """
        Execute a raw SQL query.

        Always pass user input through `params` (e.g. `"... WHERE id = :id"`, `{"id": 1}`), never format it
        into the query string.

        Args:
            query: SQL query string
            params: Optional query parameters

        Returns:
            Returned rows (empty for statements that don't return rows)
        """
        async with self.get_session() as session:
            result = await session.execute(text(query), params or {})
            rows = list(result.all()) if result.returns_rows else []
            await session.commit()
            return rows

    async def health_check(self) -> bool:
        """
        Check if database connection is healthy.

        Returns:
            True if connection is healthy, False otherwise
        """
        try:
            async with self.get_session() as session:
                await session.execute(select(1))
            return True
        except Exception as e:
            self.logger.error(f"Database health check failed: {e}")
            return False
