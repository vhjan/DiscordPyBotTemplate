"""
Tests that run commands with fake interactions, without connecting to Discord.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/vhjan
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from discord import app_commands
from discord.ext import commands

from bot.core.bot import DiscordBot
from bot.database.models import CommandLog, ErrorLog
from tests.conftest import make_interaction


async def run_command(bot: DiscordBot, name: str, **options: str) -> discord.Interaction:
    """Run a slash command, and wait for the events it triggers (e.g. the command log)."""
    interaction = make_interaction(bot, name, **options)
    try:
        await bot.tree._call(interaction)
    except app_commands.AppCommandError as e:  # Same as CommandTree does for real interactions
        await bot.tree.on_error(interaction, e)
    events = [task for task in asyncio.all_tasks() if task.get_name().startswith("discord.py:")]
    await asyncio.gather(*events)
    return interaction


def reply(interaction: discord.Interaction) -> str:
    """The text of the only reply to an interaction."""
    interaction.response.send_message.assert_awaited_once()
    call = interaction.response.send_message.await_args
    return call.args[0] if call.args else call.kwargs["content"]


async def test_ping_before_first_heartbeat(bot: DiscordBot) -> None:
    """The latency is NaN until Discord has answered the first heartbeat."""
    assert "not measured yet" in reply(await run_command(bot, "ping"))


async def test_slash_command_is_logged(bot: DiscordBot) -> None:
    await run_command(bot, "ping")
    [log] = await bot.db.get_all(CommandLog)
    assert (log.command_name, log.is_slash_command, log.success) == ("ping", True, True)
    assert log.execution_time is not None and 0 <= log.execution_time < 5


async def test_hybrid_command_counts_once(bot: DiscordBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Hybrid commands go through both the app command and the prefix command code."""
    check_rate_limit = MagicMock(return_value=None)
    monkeypatch.setattr(bot, "check_rate_limit", check_rate_limit)
    monkeypatch.setattr("discord.ext.commands.Context.send", AsyncMock())

    @bot.hybrid_command()
    async def repeat(ctx: commands.Context, text: str) -> None:
        """Repeat a message."""
        await ctx.send(text)

    await run_command(bot, "repeat", text="hi")

    check_rate_limit.assert_called_once()
    [log] = await bot.db.get_all(CommandLog)
    assert (log.command_name, log.command_args, log.is_slash_command) == ("repeat", "text=hi", True)


async def test_unexpected_error_is_reported(bot: DiscordBot) -> None:
    @bot.tree.command(name="broken")
    async def broken(interaction: discord.Interaction) -> None:
        raise RuntimeError("boom")

    assert "An error occurred" in reply(await run_command(bot, "broken"))
    [error] = await bot.db.get_all(ErrorLog)
    assert (error.command_name, error.error_type, error.error_message) == ("broken", "RuntimeError", "boom")
    [log] = await bot.db.get_all(CommandLog)
    assert log.success is False


async def test_own_error_handler_replaces_the_global_one(bot: DiscordBot) -> None:
    @bot.tree.command(name="handled")
    async def handled(interaction: discord.Interaction) -> None:
        raise RuntimeError("boom")

    @handled.error
    async def on_handled_error(interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        await interaction.response.send_message("handled it myself")

    assert reply(await run_command(bot, "handled")) == "handled it myself"


async def test_hybrid_command_uses_the_error_handler_of_its_cog(bot: DiscordBot) -> None:
    """discord.py doesn't call app command error handlers for hybrid commands."""

    class Handled(commands.Cog):
        @commands.hybrid_command()
        async def broken(self, ctx: commands.Context) -> None:
            """Fails."""
            raise RuntimeError("boom")

        async def cog_app_command_error(
            self, interaction: discord.Interaction, error: app_commands.AppCommandError
        ) -> None:
            await interaction.response.send_message("handled it myself")

    await bot.add_cog(Handled())
    assert reply(await run_command(bot, "broken")) == "handled it myself"
    [log] = await bot.db.get_all(CommandLog)
    assert log.success is False


async def test_hybrid_command_error_without_handler_is_reported(bot: DiscordBot) -> None:
    @bot.hybrid_command()
    async def broken(ctx: commands.Context) -> None:
        """Fails."""
        raise RuntimeError("boom")

    assert "An error occurred" in reply(await run_command(bot, "broken"))
    [error] = await bot.db.get_all(ErrorLog)
    assert error.error_type == "RuntimeError"


async def test_rate_limited_command_does_not_run(bot: DiscordBot, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bot, "check_rate_limit", MagicMock(return_value=12.0))
    assert "Try again in 12.0 seconds" in reply(await run_command(bot, "ping"))


async def test_event_listener_errors_are_reported(bot: DiscordBot) -> None:
    async def on_test() -> None:
        raise RuntimeError("boom")

    await bot._run_event(on_test, "on_test")
    [error] = await bot.db.get_all(ErrorLog)
    assert (error.command_name, error.error_type) == ("on_test", "RuntimeError")


async def test_admin_cannot_unload_itself(bot: DiscordBot) -> None:
    interaction = MagicMock()
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()

    admin = bot.get_cog("Admin")
    await admin._manage_extension(interaction, "unload", "admin")
    assert "bot.cogs.admin" in bot.extensions

    await admin._manage_extension(interaction, "unload", "general")
    assert "bot.cogs.general" not in bot.extensions
