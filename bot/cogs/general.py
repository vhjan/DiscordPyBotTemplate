"""
General commands cog.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

from __future__ import annotations

import math
import platform
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from bot.database.models import GuildConfig

if TYPE_CHECKING:
    from bot.core.bot import DiscordBot


class General(commands.Cog):
    """General purpose commands."""

    def __init__(self, bot: DiscordBot):
        """
        Initialize the General cog.

        Args:
            bot: The bot instance
        """
        self.bot = bot

    @app_commands.command(name="ping", description="Check bot latency")
    async def ping(self, interaction: discord.Interaction) -> None:
        """Check bot latency."""
        # The latency isn't a finite number until Discord has answered the first heartbeat
        latency = f"{self.bot.latency * 1000:.0f}ms" if math.isfinite(self.bot.latency) else "not measured yet"
        await interaction.response.send_message(f"🏓 Pong! Latency: {latency}")

    @app_commands.command(name="info", description="Display bot information")
    async def info(self, interaction: discord.Interaction) -> None:
        """Display bot information."""
        prefix = self.bot.config.discord_prefix
        if interaction.guild_id:
            prefix = await self.bot.get_guild_prefix(interaction.guild_id) or prefix

        embed = discord.Embed(
            title=f"{self.bot.config.bot_name} Information",
            color=discord.Color.blue(),
            description=f"A professional Discord bot built with discord.py {discord.__version__}",
        )

        embed.add_field(name="Version", value=self.bot.config.bot_version, inline=True)
        embed.add_field(name="Environment", value=self.bot.config.environment.value, inline=True)
        embed.add_field(name="Prefix", value=prefix, inline=True)

        embed.add_field(name="Guilds", value=len(self.bot.guilds), inline=True)
        embed.add_field(name="Users", value=len(self.bot.users), inline=True)
        embed.add_field(
            name="Commands",
            value=f"{len(self.bot.tree.get_commands())} slash, {len(self.bot.commands)} prefix",
            inline=True,
        )

        if self.bot.uptime:
            hours, remainder = divmod(int(self.bot.uptime), 3600)
            minutes, seconds = divmod(remainder, 60)
            uptime_str = f"{hours}h {minutes}m {seconds}s"
            embed.add_field(name="Uptime", value=uptime_str, inline=True)

        embed.add_field(name="Python", value=platform.python_version(), inline=True)
        embed.add_field(
            name="Platform",
            value=f"{platform.system()} {platform.release()}",
            inline=True,
        )

        embed.set_thumbnail(url=self.bot.user.display_avatar.url)
        embed.set_footer(text=f"Requested by {interaction.user}", icon_url=interaction.user.display_avatar.url)

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="serverinfo", description="Display server information")
    @app_commands.guild_only()
    async def serverinfo(self, interaction: discord.Interaction) -> None:
        """Display server information."""
        guild = interaction.guild

        embed = discord.Embed(
            title=guild.name,
            color=discord.Color.blue(),
            description=guild.description or "No description set",
        )

        embed.add_field(name="Server ID", value=guild.id, inline=True)
        # owner_id instead of owner: guild.owner is None when the member isn't cached
        embed.add_field(name="Owner", value=f"<@{guild.owner_id}>", inline=True)
        embed.add_field(
            name="Created",
            value=discord.utils.format_dt(guild.created_at, style="R"),
            inline=True,
        )

        embed.add_field(name="Members", value=guild.member_count, inline=True)
        embed.add_field(name="Roles", value=len(guild.roles), inline=True)
        embed.add_field(name="Channels", value=len(guild.channels), inline=True)

        embed.add_field(name="Boost Level", value=f"Level {guild.premium_tier}", inline=True)
        embed.add_field(name="Boosts", value=guild.premium_subscription_count or 0, inline=True)

        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)

        await interaction.response.send_message(embed=embed)

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild) -> None:
        """Handle bot joining a new guild."""
        self.bot.logger.info(f"Joined new guild: {guild.name} (ID: {guild.id})")

        # Create default guild config (the bot may have been in this guild before, so check first)
        if self.bot.db:
            try:
                if await self.bot.db.get(GuildConfig, guild.id) is None:
                    await self.bot.db.create(GuildConfig(guild_id=guild.id, timezone=self.bot.config.timezone))
                    self.bot.logger.info(f"Created config for guild {guild.id}")
            except Exception:
                self.bot.logger.exception("Failed to create guild config")

    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild) -> None:
        """Handle bot leaving a guild."""
        self.bot.logger.info(f"Left guild: {guild.name} (ID: {guild.id})")


async def setup(bot: DiscordBot) -> None:
    """
    Load the General cog.

    Args:
        bot: The bot instance
    """
    await bot.add_cog(General(bot))
