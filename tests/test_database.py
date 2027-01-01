"""
Tests for the database manager and migrations.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/vhjan
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, DateTime, bindparam, inspect, text
from sqlalchemy.exc import StatementError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.core.config import BotConfig, DatabaseType
from bot.database.manager import ALEMBIC_INI, DatabaseManager, run_migrations
from bot.database.models import Base, CommandLog, ErrorLog, GuildConfig, UserData, utcnow
from bot.utils.logger import setup_logging
from tests.conftest import drop_tables, make_config


async def test_crud(db: DatabaseManager) -> None:
    user = await db.create(UserData(user_id=1, username="test"))
    assert user.level == 1
    assert user.created_at is not None

    user.experience = 50
    await db.update(user)
    assert (await db.get(UserData, 1)).experience == 50

    await db.delete(user)
    assert await db.get(UserData, 1) is None


async def test_update_inserts_missing_record(db: DatabaseManager) -> None:
    await db.update(GuildConfig(guild_id=42, prefix="?"))
    assert (await db.get(GuildConfig, 42)).prefix == "?"


async def test_session_rolls_back_on_error(db: DatabaseManager) -> None:
    try:
        async with db.session() as session:
            session.add(UserData(user_id=2, username="rollback"))
            await session.flush()
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    assert await db.get(UserData, 2) is None


async def test_execute_raw(db: DatabaseManager) -> None:
    await db.create(UserData(user_id=3, username="raw"))
    rows = await db.execute_raw("SELECT username FROM user_data WHERE user_id = :id", {"id": 3})
    assert rows[0].username == "raw"


async def test_health_check(db: DatabaseManager) -> None:
    assert await db.health_check() is True


async def test_creates_sqlite_folder(tmp_path: Path) -> None:
    config = make_config(database_url=f"sqlite+aiosqlite:///{tmp_path / 'nested' / 'bot.db'}")
    manager = DatabaseManager(config, setup_logging(config))
    await manager.initialize()
    await manager.close()
    assert (tmp_path / "nested" / "bot.db").exists()


async def test_startup_migrations(db_config: BotConfig) -> None:
    config = db_config.model_copy(update={"database_migrations": True})
    manager = DatabaseManager(config, setup_logging(config))
    await manager.initialize()
    async with manager.engine.connect() as conn:
        tables = await conn.run_sync(lambda sync_conn: set(inspect(sync_conn).get_table_names()))
    if config.database_type == DatabaseType.SQLITE:
        # Disabled while migrating, must be enabled again afterwards
        assert (await manager.execute_raw("PRAGMA foreign_keys"))[0][0] == 1
    await drop_tables(manager)
    await manager.close()
    assert set(Base.metadata.tables) <= tables
    assert "alembic_version" in tables


async def test_datetimes_are_timezone_aware(db: DatabaseManager) -> None:
    """SQLite doesn't store timezones, so this fails with a plain DateTime(timezone=True) column."""
    await db.create(UserData(user_id=1, username="test"))
    user = await db.get(UserData, 1)
    assert user.created_at.tzinfo is UTC
    assert utcnow() - user.created_at < timedelta(minutes=1)


async def test_naive_datetimes_are_rejected(db: DatabaseManager) -> None:
    with pytest.raises(StatementError, match="timezone-aware"):
        await db.create(UserData(user_id=1, username="test", created_at=datetime(2026, 1, 1)))  # noqa: DTZ001


async def test_get_by_other_column(db: DatabaseManager) -> None:
    await db.create(UserData(user_id=1, username="test"))
    assert (await db.get(UserData, "test", "username")).user_id == 1


async def test_delete_old_logs(db: DatabaseManager) -> None:
    now = utcnow()
    for days in (1, 100):
        timestamp = now - timedelta(days=days)
        await db.create(CommandLog(channel_id=1, user_id=1, command_name=f"{days} days", timestamp=timestamp))
        await db.create(ErrorLog(error_type="Error", error_message=f"{days} days", timestamp=timestamp))

    assert await db.delete_logs_before(now - timedelta(days=90)) == 2
    assert [log.command_name for log in await db.get_all(CommandLog)] == ["1 days"]
    assert [log.error_message for log in await db.get_all(ErrorLog)] == ["1 days"]


def test_migrations_match_models(tmp_path: Path) -> None:
    """Fails when a model was changed without generating a migration (`alembic revision --autogenerate`)."""
    alembic_config = Config(ALEMBIC_INI)
    # Set the URL directly, otherwise the migrations run on the database in your .env
    alembic_config.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{tmp_path / 'bot.db'}")
    command.upgrade(alembic_config, "head")
    command.check(alembic_config)


async def test_upgrade_from_before_migrations(db_config: BotConfig) -> None:
    """Databases from before the template had migrations are stamped as the first revision, and then upgraded."""
    created_at = datetime(2026, 1, 1, 12, tzinfo=UTC)
    manager = DatabaseManager(db_config, setup_logging(db_config))
    # Connect without creating the tables
    manager.engine = create_async_engine(db_config.database_url)
    manager.session_factory = async_sessionmaker(manager.engine, expire_on_commit=False)

    def upgrade(connection: Connection) -> None:
        if connection.dialect.name == "postgresql":
            # Stored as UTC, so the timezone of the server must not change the converted values
            connection.exec_driver_sql("SET TIME ZONE 'Europe/Brussels'")
        run_migrations(connection, "7c1e5f0a94b3")
        for guild_id, prefix in ((1, "!"), (2, "?")):
            connection.execute(
                text(
                    "INSERT INTO guild_config VALUES (:id, :prefix, 'en', 'UTC', NULL, NULL, NULL, :now, :now)"
                ).bindparams(bindparam("now", type_=DateTime())),
                {"id": guild_id, "prefix": prefix, "now": created_at.replace(tzinfo=None)},
            )
        run_migrations(connection, "head", x_arguments=["old_prefix=!"])
        assert {index["name"] for index in inspect(connection).get_indexes("error_log")} == {"ix_error_log_timestamp"}

    try:
        async with manager.engine.begin() as conn:
            await conn.run_sync(upgrade)
        follows_default, custom = await manager.get_all(GuildConfig)
        assert (follows_default.prefix, custom.prefix) == (None, "?")
        assert follows_default.created_at == created_at
    finally:
        await drop_tables(manager)
        await manager.close()


async def test_update_only_writes_changes(db: DatabaseManager) -> None:
    """Otherwise a command that loaded the record earlier would undo the changes of another command."""
    await db.create(UserData(user_id=1, username="test"))
    first, second = await db.get(UserData, 1), await db.get(UserData, 1)
    assert first and second
    first.level = 9
    await db.update(first)
    second.experience = 50
    await db.update(second)
    user = await db.get(UserData, 1)
    assert (user.level, user.experience) == (9, 50)


async def test_update_same_object_twice(db: DatabaseManager) -> None:
    user = await db.create(UserData(user_id=1, username="test"))
    updated_at = user.updated_at
    for _ in range(2):
        user.experience += 50
        await db.update(user)
        assert user.updated_at > updated_at
        updated_at = user.updated_at
    assert (await db.get(UserData, 1)).experience == 100


async def test_update_new_object_keeps_other_columns(db: DatabaseManager) -> None:
    await db.create(UserData(user_id=1, username="old", level=5))
    await db.update(UserData(user_id=1, username="new"))
    user = await db.get(UserData, 1)
    assert (user.username, user.level) == ("new", 5)


async def test_deleted_record(db: DatabaseManager) -> None:
    """Deleting twice is fine (e.g. two users clicking the same button), and updating inserts the record again."""
    user = await db.create(UserData(user_id=1, username="test", level=5))
    await db.delete(user)
    await db.delete(user)
    user.experience = 50
    await db.update(user)
    user = await db.get(UserData, 1)
    assert (user.level, user.experience) == (5, 50)
