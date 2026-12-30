"""
Tests for the bot setup, cogs and commands, without connecting to Discord.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

from __future__ import annotations

from unittest.mock import MagicMock

import discord

from bot.core.bot import DiscordBot
from tests.conftest import make_config


async def test_all_cogs_load(bot: DiscordBot) -> None:
    assert {f"bot.cogs.{name}" for name in bot.available_extensions()} == set(bot.extensions)


async def test_app_command_payloads_are_valid(bot: DiscordBot) -> None:
    """Building the payloads that are sent to Discord on sync catches invalid names, descriptions and options."""
    payloads = [command.to_dict(bot.tree) for command in bot.tree.get_commands()]
    names = [payload["name"] for payload in payloads]
    assert "admin" in names
    assert "ping" in names


async def test_cogs_can_be_reloaded(bot: DiscordBot) -> None:
    for name in list(bot.extensions):
        await bot.reload_extension(name)


async def test_ignored_cogs_are_skipped(config) -> None:
    instance = DiscordBot(config=config.model_copy(update={"ignored_cogs": "template_ui,template_events"}))
    async with instance:
        await instance._load_extensions()
        assert "bot.cogs.template_ui" not in instance.extensions
        assert "bot.cogs.general" in instance.extensions


async def test_guild_prefix_is_cached(bot: DiscordBot) -> None:
    assert await bot.get_guild_prefix(1) is None
    await bot.set_guild_prefix(1, "?")
    bot._prefix_cache.clear()
    assert await bot.get_guild_prefix(1) == "?"


async def test_guild_prefix_replaces_the_default(bot: DiscordBot) -> None:
    bot._connection.user = MagicMock(id=99)
    message = MagicMock(spec=discord.Message)
    message.guild.id = 1

    assert await bot._get_prefix(bot, message) == ["<@99> ", "<@!99> ", "!"]
    await bot.set_guild_prefix(1, "?")
    assert await bot._get_prefix(bot, message) == ["<@99> ", "<@!99> ", "?"]


def test_rate_limit() -> None:
    bot = DiscordBot(config=make_config(max_commands_per_minute=2))
    message = MagicMock(spec=discord.Message)
    message.author.id = 1

    assert bot.check_rate_limit(message) is None
    assert bot.check_rate_limit(message) is None
    assert bot.check_rate_limit(message) is not None  # Third command within a minute

    other_user = MagicMock(spec=discord.Message)
    other_user.author.id = 2
    assert bot.check_rate_limit(other_user) is None


def test_rate_limit_disabled() -> None:
    bot = DiscordBot(config=make_config(max_commands_per_minute=0))
    message = MagicMock(spec=discord.Message)
    message.author.id = 1
    assert all(bot.check_rate_limit(message) is None for _ in range(100))


def test_presence_from_config() -> None:
    bot = DiscordBot(config=make_config(presence_type="custom", presence_text="Hello"))
    assert isinstance(bot.activity, discord.CustomActivity)

    bot = DiscordBot(config=make_config(presence_type="streaming", presence_url="https://twitch.tv/test"))
    assert isinstance(bot.activity, discord.Streaming)

    bot = DiscordBot(config=make_config(enable_presence_update=False))
    assert bot.activity is None
