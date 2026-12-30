"""
Tests for starting and stopping the bot.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

from __future__ import annotations

import asyncio
import os
import signal
import sys
from typing import Any

import pytest
from discord.ext import commands

from bot.core.bot import DiscordBot
from bot.core.config import BotConfig
from tests.conftest import make_config


@pytest.fixture
def closed(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replace the connection to Discord, and record when the database is closed."""
    events: list[str] = []

    async def fake_start(self: DiscordBot, *args: Any, **kwargs: Any) -> None:
        await self.setup_hook()
        close_database = self.db.close

        async def slow_close() -> None:
            await asyncio.sleep(0.05)
            await close_database()
            events.append("database")

        monkeypatch.setattr(self.db, "close", slow_close)
        self.on_fake_start()
        while not self.is_closed():  # noqa: ASYNC110
            await asyncio.sleep(0.01)

    monkeypatch.setattr(commands.Bot, "start", fake_start)
    return events


@pytest.mark.parametrize("use_uvloop", [True, False])
def test_close_from_a_command_finishes_the_cleanup(config: BotConfig, closed: list[str], use_uvloop: bool) -> None:
    """/admin shutdown calls close() from a task that is cancelled as soon as the event loop stops."""
    bot = DiscordBot(config=config.model_copy(update={"use_uvloop": use_uvloop}))
    tasks = []
    bot.on_fake_start = lambda: tasks.append(asyncio.ensure_future(bot.close()))
    bot.run()
    assert closed == ["database"]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no SIGTERM handlers")
@pytest.mark.parametrize("use_uvloop", [True, False])
def test_sigterm_closes_the_bot(config: BotConfig, closed: list[str], use_uvloop: bool) -> None:
    """Sent by `docker stop`."""
    bot = DiscordBot(config=config.model_copy(update={"use_uvloop": use_uvloop}))
    bot.on_fake_start = lambda: os.kill(os.getpid(), signal.SIGTERM)
    bot.run()
    assert closed == ["database"]


def test_run_without_token() -> None:
    with pytest.raises(ValueError, match="DISCORD_TOKEN"):
        DiscordBot(config=make_config(discord_token=None)).run()
