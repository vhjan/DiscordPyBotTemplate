"""
Admin commands cog.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

import discord
from discord import app_commands
from discord.ext import commands

if TYPE_CHECKING:
    from bot.core.bot import DiscordBot

SyncSpec = Literal["global", "current", "copy", "clear"]
COGS_PREFIX = "bot.cogs."


# GroupCog: all slash commands below become subcommands of /admin.
# default_permissions hides the group for members without Administrator (server admins can change this
# under Server Settings > Integrations), the owner check in interaction_check is what actually protects it.
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
class Admin(commands.GroupCog, group_name="admin", group_description="Bot owner commands"):
    """Administrative commands."""

    def __init__(self, bot: DiscordBot):
        """
        Initialize the Admin cog.

        Args:
            bot: The bot instance
        """
        self.bot = bot
        super().__init__()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        """
        Check if user has permission to use admin commands.

        Args:
            interaction: The interaction

        Returns:
            True if user is authorized
        """
        return await self.bot.is_owner(interaction.user)

    async def _sync(self, guild: discord.Guild | None, spec: SyncSpec) -> str:
        """
        Sync slash commands.

        Args:
            guild: The guild the command was used in
            spec: global (default), current, copy, or clear

        Returns:
            Message describing the result
        """
        if spec == "global":
            synced = await self.bot.tree.sync()
            return f"✅ Synced {len(synced)} commands globally"

        if guild is None:
            return "❌ This sync option can only be used in a server"

        if spec == "current":
            synced = await self.bot.tree.sync(guild=guild)
            return f"✅ Synced {len(synced)} commands to current guild"
        if spec == "copy":
            self.bot.tree.copy_global_to(guild=guild)
            synced = await self.bot.tree.sync(guild=guild)
            return f"✅ Copied and synced {len(synced)} commands to current guild"

        self.bot.tree.clear_commands(guild=guild)
        await self.bot.tree.sync(guild=guild)
        return "✅ Cleared commands from current guild"

    @commands.command(name="sync", hidden=True)
    @commands.is_owner()
    async def sync_prefix(self, ctx: commands.Context, spec: SyncSpec = "global") -> None:
        """
        Sync slash commands (Prefix version).
        Usage: !sync [global|current|copy|clear]
        """
        async with ctx.typing():
            await ctx.reply(await self._sync(ctx.guild, spec))

    @commands.command(name="dbhealth", hidden=True)
    @commands.is_owner()
    async def dbhealth_prefix(self, ctx: commands.Context) -> None:
        """Check database connection health (Prefix version)."""
        await ctx.reply(await self._database_health())

    @app_commands.command(name="sync", description="Sync slash commands")
    @app_commands.describe(spec="Sync specification: global (default), current, copy, or clear")
    @app_commands.choices(
        spec=[
            app_commands.Choice(name="Global", value="global"),
            app_commands.Choice(name="Current Guild", value="current"),
            app_commands.Choice(name="Copy Global to Guild", value="copy"),
            app_commands.Choice(name="Clear Guild", value="clear"),
        ]
    )
    async def sync_commands(
        self,
        interaction: discord.Interaction,
        spec: app_commands.Choice[str] | None = None,
    ) -> None:
        """
        Sync slash commands.

        Args:
            spec: Sync specification choice
        """
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(await self._sync(interaction.guild, spec.value if spec else "global"))

    async def _loaded_extension_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        """Suggest loaded extensions."""
        names = sorted(name.removeprefix(COGS_PREFIX) for name in self.bot.extensions)
        return [app_commands.Choice(name=name, value=name) for name in names if current.lower() in name.lower()][:25]

    async def _unloaded_extension_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        """Suggest extensions in the cogs folder that aren't loaded."""
        names = [name for name in self.bot.available_extensions() if f"{COGS_PREFIX}{name}" not in self.bot.extensions]
        return [app_commands.Choice(name=name, value=name) for name in names if current.lower() in name.lower()][:25]

    async def _manage_extension(self, interaction: discord.Interaction, action: str, extension: str) -> None:
        """Load, reload or unload an extension and report the result."""
        # Loading an extension can take longer than the 3 seconds Discord waits for a response
        await interaction.response.defer(ephemeral=True)

        if action == "unload" and f"{COGS_PREFIX}{extension}" == __name__:
            await interaction.followup.send("❌ The admin extension can't unload itself, reload it instead")
            return

        method = {
            "load": self.bot.load_extension,
            "reload": self.bot.reload_extension,
            "unload": self.bot.unload_extension,
        }[action]

        try:
            await method(f"{COGS_PREFIX}{extension}")
        except commands.ExtensionError as e:
            self.bot.logger.error(f"Failed to {action} extension {extension}", exc_info=e)
            await interaction.followup.send(f"❌ Failed to {action} extension: {e}"[:2000])
            return

        await interaction.followup.send(
            f"✅ {action.capitalize()}ed extension: {extension}\n"
            "-# Added, removed or changed the options of a slash command? Use `/admin sync` to update Discord."
        )
        self.bot.logger.info(f"{action.capitalize()}ed extension: {extension}")

    @app_commands.command(name="reload", description="Reload a cog/extension")
    @app_commands.describe(extension="Name of the extension to reload")
    @app_commands.autocomplete(extension=_loaded_extension_autocomplete)
    async def reload_extension(self, interaction: discord.Interaction, extension: str) -> None:
        """
        Reload a cog/extension.

        Args:
            extension: Name of the extension to reload
        """
        await self._manage_extension(interaction, "reload", extension)

    @app_commands.command(name="load", description="Load a cog/extension")
    @app_commands.describe(extension="Name of the extension to load")
    @app_commands.autocomplete(extension=_unloaded_extension_autocomplete)
    async def load_extension(self, interaction: discord.Interaction, extension: str) -> None:
        """
        Load a cog/extension.

        Args:
            extension: Name of the extension to load
        """
        await self._manage_extension(interaction, "load", extension)

    @app_commands.command(name="unload", description="Unload a cog/extension")
    @app_commands.describe(extension="Name of the extension to unload")
    @app_commands.autocomplete(extension=_loaded_extension_autocomplete)
    async def unload_extension(self, interaction: discord.Interaction, extension: str) -> None:
        """
        Unload a cog/extension.

        Args:
            extension: Name of the extension to unload
        """
        await self._manage_extension(interaction, "unload", extension)

    @app_commands.command(name="cogs", description="List all loaded cogs")
    async def list_cogs(self, interaction: discord.Interaction) -> None:
        """List all loaded cogs."""
        cogs = list(self.bot.cogs.keys())

        if not cogs:
            await interaction.response.send_message("No cogs loaded.", ephemeral=True)
            return

        embed = discord.Embed(
            title="Loaded Cogs",
            description="\n".join(f"• {cog}" for cog in sorted(cogs)),
            color=discord.Color.blue(),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="shutdown", description="Shutdown the bot")
    async def shutdown_bot(self, interaction: discord.Interaction) -> None:
        """Shutdown the bot."""
        await interaction.response.send_message("👋 Shutting down...", ephemeral=True)
        self.bot.logger.info(f"Shutdown command issued by {interaction.user}")
        await self.bot.close()

    @app_commands.command(name="dbhealth", description="Check database connection health")
    async def database_health(self, interaction: discord.Interaction) -> None:
        """Check database connection health."""
        await interaction.response.send_message(await self._database_health(), ephemeral=True)

    async def _database_health(self) -> str:
        """Check the database and return a status message."""
        if not self.bot.db:
            return "❌ Database not initialized"
        if await self.bot.db.health_check():
            return "✅ Database connection is healthy"
        return "❌ Database connection is unhealthy"


async def setup(bot: DiscordBot) -> None:
    """
    Load the Admin cog.

    Args:
        bot: The bot instance
    """
    await bot.add_cog(Admin(bot))
