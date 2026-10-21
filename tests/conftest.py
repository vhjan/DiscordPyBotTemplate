"""
Shared test fixtures.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from bot.core.bot import DiscordBot
from bot.core.config import BotConfig
from bot.database.manager import DatabaseManager


def make_config(**overrides: Any) -> BotConfig:
    """Create a config that ignores the local .env file."""
    defaults: dict[str, Any] = {"discord_token": "test-token", "log_to_file": False}
    return BotConfig(_env_file=None, **(defaults | overrides))  # type: ignore[call-arg]


@pytest.fixture
def config(tmp_path: Path) -> BotConfig:
    return make_config(database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")


@pytest.fixture
async def db(config: BotConfig) -> AsyncIterator[DatabaseManager]:
    bot = DiscordBot(config=config)
    manager = DatabaseManager(config, bot.logger)
    await manager.initialize()
    yield manager
    await manager.close()


@pytest.fixture
async def bot(config: BotConfig) -> AsyncIterator[DiscordBot]:
    """A bot with the database initialized and all cogs loaded, without connecting to Discord."""
    instance = DiscordBot(config=config)
    async with instance:  # Sets up the internal event loop state without logging in
        await instance._initialize_database()
        await instance._load_extensions()
        yield instance
