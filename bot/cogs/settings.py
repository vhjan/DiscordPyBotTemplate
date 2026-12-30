"""
Server settings cog.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

if TYPE_CHECKING:
    from bot.core.bot import DiscordBot


@app_commands.default_permissions(manage_guild=True)
@app_commands.guild_only()
class Settings(commands.GroupCog, group_name="settings", group_description="Configure the bot for this server"):
    """Per-server bot settings."""

    def __init__(self, bot: DiscordBot):
        """
        Initialize the Settings cog.

        Args:
            bot: The bot instance
        """
        self.bot = bot
        super().__init__()

    @app_commands.command(name="prefix", description="Show or change the prefix for text commands")
    @app_commands.describe(prefix="The new prefix (leave empty to show the current prefix)")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def prefix(
        self, interaction: discord.Interaction, prefix: app_commands.Range[str, 1, 10] | None = None
    ) -> None:
        """
        Show or change the prefix used for text commands in this server.

        Args:
            prefix: The new prefix
        """
        current = await self.bot.get_guild_prefix(interaction.guild_id) or self.bot.config.discord_prefix

        if prefix is None:
            await interaction.response.send_message(f"The prefix in this server is `{current}`", ephemeral=True)
            return

        # Discord strips whitespace around messages, so a prefix starting with a space would never match
        prefix = prefix.strip()
        if not prefix:
            await interaction.response.send_message("❌ The prefix can't be empty", ephemeral=True)
            return

        # Storing None means "use the default prefix", so changing DISCORD_PREFIX later still applies
        await self.bot.set_guild_prefix(
            interaction.guild_id, None if prefix == self.bot.config.discord_prefix else prefix
        )
        await interaction.response.send_message(f"✅ Prefix changed from `{current}` to `{prefix}`", ephemeral=True)

    @app_commands.command(name="reset-prefix", description="Reset the prefix for text commands to the default")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def reset_prefix(self, interaction: discord.Interaction) -> None:
        """Reset the prefix of this server to the default prefix."""
        await self.bot.set_guild_prefix(interaction.guild_id, None)
        await interaction.response.send_message(
            f"✅ Prefix reset to `{self.bot.config.discord_prefix}`", ephemeral=True
        )


async def setup(bot: DiscordBot) -> None:
    """
    Load the Settings cog.

    Args:
        bot: The bot instance
    """
    await bot.add_cog(Settings(bot))
