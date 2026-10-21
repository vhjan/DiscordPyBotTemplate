"""
Tests for the database manager and migrations.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from bot.database.manager import ALEMBIC_INI, DatabaseManager
from bot.database.models import Base, GuildConfig, UserData
from bot.utils.logger import setup_logger
from tests.conftest import make_config


async def test_crud(db: DatabaseManager) -> None:
    user = await db.create(UserData(user_id=1, username="test"))
    assert user.level == 1
    assert user.created_at is not None

    user.experience = 50
    await db.update(user)
    assert (await db.get(UserData, 1, "user_id")).experience == 50

    await db.delete(user)
    assert await db.get(UserData, 1, "user_id") is None


async def test_update_inserts_missing_record(db: DatabaseManager) -> None:
    await db.update(GuildConfig(guild_id=42, prefix="?"))
    assert (await db.get(GuildConfig, 42, "guild_id")).prefix == "?"


async def test_session_rolls_back_on_error(db: DatabaseManager) -> None:
    try:
        async with db.session() as session:
            session.add(UserData(user_id=2, username="rollback"))
            await session.flush()
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    assert await db.get(UserData, 2, "user_id") is None


async def test_execute_raw(db: DatabaseManager) -> None:
    await db.create(UserData(user_id=3, username="raw"))
    rows = await db.execute_raw("SELECT username FROM user_data WHERE user_id = :id", {"id": 3})
    assert rows[0].username == "raw"


async def test_health_check(db: DatabaseManager) -> None:
    assert await db.health_check() is True


async def test_creates_sqlite_folder(tmp_path: Path) -> None:
    config = make_config(database_url=f"sqlite+aiosqlite:///{tmp_path / 'nested' / 'bot.db'}")
    manager = DatabaseManager(config, setup_logger("test", config))
    await manager.initialize()
    await manager.close()
    assert (tmp_path / "nested" / "bot.db").exists()


async def test_startup_migrations(tmp_path: Path) -> None:
    config = make_config(database_url=f"sqlite+aiosqlite:///{tmp_path / 'bot.db'}", database_migrations=True)
    manager = DatabaseManager(config, setup_logger("test", config))
    await manager.initialize()
    async with manager.engine.connect() as conn:
        tables = await conn.run_sync(lambda sync_conn: set(inspect(sync_conn).get_table_names()))
    await manager.close()
    assert set(Base.metadata.tables) <= tables
    assert "alembic_version" in tables


def test_migrations_match_models(tmp_path: Path, monkeypatch) -> None:
    """Fails when a model was changed without generating a migration (`alembic revision --autogenerate`)."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path / 'bot.db'}")
    alembic_config = Config(ALEMBIC_INI)
    command.upgrade(alembic_config, "head")
    command.check(alembic_config)
