"""
Custom app command tree with global rate limiting and error handling.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

from __future__ import annotations

import contextlib
import time
from typing import TYPE_CHECKING

import discord
from discord import app_commands

if TYPE_CHECKING:
    from bot.core.bot import DiscordBot


class RateLimited(app_commands.CommandOnCooldown):
    """Raised when a user exceeds the global rate limit (MAX_COMMANDS_PER_MINUTE), before the command runs."""


class BotCommandTree(app_commands.CommandTree["DiscordBot"]):
    """Command tree that applies the global per-user rate limit and replies with friendly error messages."""

    async def interaction_check(self, interaction: discord.Interaction[DiscordBot], /) -> bool:
        """
        Global check that runs before every app command (slash commands and context menus).

        Args:
            interaction: The interaction

        Returns:
            True if the command may run
        """
        # Don't rate limit autocomplete, it fires on every keystroke
        if interaction.type is not discord.InteractionType.application_command:
            return True

        # Used to measure the execution time for the command log
        interaction.extras["started_at"] = time.perf_counter()

        retry_after = self.client.check_rate_limit(interaction)
        if retry_after is not None:
            raise RateLimited(self.client.rate_limit_cooldown, retry_after)
        return True

    async def on_error(
        self, interaction: discord.Interaction[DiscordBot], error: app_commands.AppCommandError, /
    ) -> None:
        """
        Global app command error handler.

        Args:
            interaction: Discord interaction
            error: The error that occurred
        """
        bot = self.client

        if bot.config.enable_command_logging and bot.db and interaction.command:
            await bot.log_app_command(interaction, interaction.command, success=False, error=error)

        # Let commands, groups and cogs with their own error handler deal with it (discord.py calls both).
        # Rate limited commands never get that far, so always reply to those here.
        command = interaction.command
        if command and not isinstance(error, RateLimited) and command._has_any_error_handlers():
            return

        if isinstance(error, app_commands.CommandOnCooldown):
            message = f"⏰ Slow down! Try again in {error.retry_after:.1f} seconds."
        elif isinstance(error, app_commands.MissingPermissions):
            message = (
                f"❌ You don't have permission to use this command. Required: {', '.join(error.missing_permissions)}"
            )
        elif isinstance(error, app_commands.BotMissingPermissions):
            message = f"❌ I don't have the required permissions. Missing: {', '.join(error.missing_permissions)}"
        elif isinstance(error, app_commands.NoPrivateMessage):
            message = "❌ This command can't be used in DMs."
        elif isinstance(error, app_commands.CheckFailure):
            message = "❌ You can't use this command."
        elif isinstance(error, app_commands.TransformerError):
            message = f"❌ Invalid value for an option: `{error.value}`"
        else:
            # Unexpected error: unwrap CommandInvokeError to get the original exception
            original = error.original if isinstance(error, app_commands.CommandInvokeError) else error
            command_name = interaction.command.qualified_name if interaction.command else "unknown"
            bot.logger.error(f"Error in app command '{command_name}': {original}", exc_info=original)

            if bot.config.enable_error_reporting and bot.db:
                await bot.log_error(original, interaction=interaction)

            message = "❌ An error occurred while executing the command."

        with contextlib.suppress(discord.HTTPException):
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
