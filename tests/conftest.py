"""
Shared test fixtures.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/vhjan
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from sqlalchemy import text

from bot.core.bot import DiscordBot
from bot.core.config import BotConfig
from bot.database.manager import DatabaseManager
from bot.database.models import Base
from bot.utils.logger import setup_logging

# Use an empty database for this: the tests delete all tables of the bot afterwards
POSTGRES_URL = os.environ.get("TEST_POSTGRES_URL")


def make_config(**overrides: Any) -> BotConfig:
    """Create a config that ignores the local .env file, and never uses the database in the environment variables."""
    defaults: dict[str, Any] = {
        "discord_token": "test-token",
        "log_to_file": False,
        "database_type": "sqlite",
        "database_url": None,
    }
    return BotConfig(_env_file=None, **(defaults | overrides))  # type: ignore[call-arg]


def make_interaction(bot: DiscordBot, command: str, **options: str) -> Any:
    """
    Create a slash command interaction like Discord would send it, with a mocked response.

    Run it with `await bot.tree._call(interaction)`, then check `interaction.response.send_message`.
    Only supports text options.
    """
    interaction_id = str(discord.utils.time_snowflake(discord.utils.utcnow()))
    data: Any = {
        "id": interaction_id,
        "application_id": "1",
        "type": 2,
        "token": "token",
        "version": 1,
        "channel_id": "5",
        "channel": {"id": "5", "type": 1},
        "user": {"id": "7", "username": "tester", "discriminator": "0", "avatar": None, "global_name": None},
        "data": {
            "id": "3",
            "name": command,
            "type": 1,
            "options": [{"name": name, "type": 3, "value": value} for name, value in options.items()],
        },
        "entitlements": [],
        "authorizing_integration_owners": {},
        "attachment_size_limit": 0,
    }
    interaction: Any = discord.Interaction(data=data, state=bot._connection)

    response = MagicMock(spec=discord.InteractionResponse)
    response.is_done.return_value = False
    response.send_message = AsyncMock()
    interaction._cs_response = response
    return interaction


@pytest.fixture
def config(tmp_path: Path) -> BotConfig:
    return make_config(database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")


@pytest.fixture(
    params=[
        "sqlite",
        pytest.param("postgresql", marks=pytest.mark.skipif(not POSTGRES_URL, reason="TEST_POSTGRES_URL not set")),
    ]
)
def db_config(request: pytest.FixtureRequest, config: BotConfig) -> BotConfig:
    """Config for each supported database, tests using this run once per database."""
    if request.param == "postgresql":
        return make_config(database_type="postgresql", database_url=POSTGRES_URL)
    return config


@pytest.fixture
async def db(db_config: BotConfig) -> AsyncIterator[DatabaseManager]:
    manager = DatabaseManager(db_config, setup_logging(db_config))
    await manager.initialize()
    yield manager
    await drop_tables(manager)
    await manager.close()


async def drop_tables(manager: DatabaseManager) -> None:
    """Delete all tables, so the next test starts with an empty database."""
    assert manager.engine is not None
    async with manager.engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.execute(text("DROP TABLE IF EXISTS alembic_version"))


@pytest.fixture
async def bot(config: BotConfig) -> AsyncIterator[DiscordBot]:
    """A bot with the database initialized and all cogs loaded, without connecting to Discord."""
    instance = DiscordBot(config=config)
    async with instance:  # Sets up the internal event loop state without logging in
        await instance._initialize_database()
        await instance._load_extensions()
        yield instance
