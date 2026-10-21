"""
Core Discord bot implementation.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

from __future__ import annotations

import asyncio
import math
import pkgutil
import sys
import time
import traceback
from pathlib import Path
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands, tasks

from bot.core.config import BotConfig, PresenceStatus, PresenceType
from bot.core.tree import BotCommandTree
from bot.database.manager import DatabaseManager
from bot.database.models import CommandLog, ErrorLog, GuildConfig
from bot.utils.logger import setup_discord_logging, setup_logger

try:
    import uvloop
except ImportError:  # Not installed, or on Windows
    uvloop = None

COGS_DIR = Path(__file__).resolve().parent.parent / "cogs"
COGS_PACKAGE = "bot.cogs"


class DiscordBot(commands.Bot):
    """
    Main Discord bot class with enterprise-level features.

    This class extends discord.ext.commands.Bot with:
    - Configuration management
    - Database integration
    - Advanced logging
    - Error tracking
    - Command usage logging (prefix and slash commands)
    - Global per-user rate limiting
    - Automatic cog loading
    - Presence management
    - Per-guild prefixes (cached)
    """

    def __init__(
        self,
        config: BotConfig | None = None,
        *args: Any,
        **kwargs: Any,
    ):
        """
        Initialize the Discord bot.

        Args:
            config: Bot configuration (loads from .env if not provided)
            *args: Additional arguments for commands.Bot
            **kwargs: Additional keyword arguments for commands.Bot
        """
        # Load configuration
        self.config = config or BotConfig()

        # Set up intents
        intents = discord.Intents(**self.config.get_intents())

        # Initialize logger
        self.logger = setup_logger(self.config.bot_name, self.config)
        setup_discord_logging(self.config)

        if self.config.owner_ids:
            kwargs.setdefault("owner_ids", self.config.owner_ids)

        # Initialize parent Bot class
        super().__init__(
            *args,
            command_prefix=self._get_prefix,
            intents=intents,
            help_command=commands.DefaultHelpCommand(),
            tree_cls=BotCommandTree,
            # Setting the presence here (instead of in on_ready) also applies it after reconnects
            activity=self._build_activity(),
            status=self._build_status(),
            # Don't ping @everyone/@here or roles by accident, e.g. when echoing user input
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True, replied_user=True),
            **kwargs,
        )

        # Initialize components
        self.db: DatabaseManager | None = None
        self.start_time: float | None = None
        self._is_ready = False

        # Guild ID -> custom prefix (None if the guild uses the default prefix)
        self._prefix_cache: dict[int, str | None] = {}

        # Global per-user rate limit shared by prefix and slash commands
        self.rate_limit_cooldown: commands.Cooldown | None = None
        self.rate_limiter: commands.CooldownMapping | None = None
        if self.config.max_commands_per_minute > 0:
            self.rate_limit_cooldown = commands.Cooldown(self.config.max_commands_per_minute, 60)
            self.rate_limiter = commands.CooldownMapping(self.rate_limit_cooldown, self._rate_limit_key)
            # call_once: run once per invocation, not again for every command the help command lists
            self.add_check(self._global_rate_limit_check, call_once=True)

        self.logger.info(f"Initializing {self.config.bot_name} v{self.config.bot_version}")
        self.logger.info(f"Environment: {self.config.environment.value}")

    # ------------------------------------------------------------------
    # Prefixes
    # ------------------------------------------------------------------

    async def _get_prefix(self, bot: DiscordBot, message: discord.Message) -> list[str]:
        """
        Get command prefix for a guild.

        Args:
            bot: Bot instance
            message: Discord message

        Returns:
            List of valid prefixes
        """
        prefixes = [self.config.discord_prefix]

        if message.guild:
            guild_prefix = await self.get_guild_prefix(message.guild.id)
            if guild_prefix and guild_prefix != self.config.discord_prefix:
                prefixes.insert(0, guild_prefix)

        return commands.when_mentioned_or(*prefixes)(bot, message)

    async def get_guild_prefix(self, guild_id: int) -> str | None:
        """
        Get the custom prefix of a guild (cached, so the database isn't queried for every message).

        Args:
            guild_id: Guild ID

        Returns:
            The custom prefix, or None if the guild uses the default prefix
        """
        if guild_id in self._prefix_cache:
            return self._prefix_cache[guild_id]

        prefix = None
        if self.db:
            try:
                guild_config = await self.db.get(GuildConfig, guild_id, "guild_id")
                prefix = guild_config.prefix if guild_config else None
            except Exception as e:
                self.logger.error(f"Error fetching guild prefix: {e}")
                return None

        self._prefix_cache[guild_id] = prefix
        return prefix

    async def set_guild_prefix(self, guild_id: int, prefix: str | None) -> None:
        """
        Set (or reset with None) the custom prefix of a guild.

        Args:
            guild_id: Guild ID
            prefix: New prefix, or None to use the default prefix
        """
        if not self.db:
            raise RuntimeError("Database not initialized")

        guild_config = await self.db.get(GuildConfig, guild_id, "guild_id") or GuildConfig(guild_id=guild_id)
        guild_config.prefix = prefix
        await self.db.update(guild_config)
        self._prefix_cache[guild_id] = prefix

    # ------------------------------------------------------------------
    # Startup
    # ------------------------------------------------------------------

    async def setup_hook(self) -> None:
        """
        Async setup hook called before the bot connects to the gateway.

        This is where we initialize database, load cogs, and perform
        other async setup operations.
        """
        self.logger.info("Running setup hook...")

        # Initialize database
        await self._initialize_database()

        # Load extensions/cogs
        await self._load_extensions()

        # Sync slash commands to the dev guild in debug mode (instant, unlike global syncs)
        if self.config.debug_mode and self.config.dev_guild_id:
            await self._sync_dev_guild()

        if self.config.healthcheck_file:
            self._healthcheck_heartbeat.start()

        self.logger.info("Setup hook completed")

    async def _initialize_database(self) -> None:
        """Initialize database connection."""
        try:
            self.db = DatabaseManager(self.config, self.logger)
            await self.db.initialize()
        except Exception as e:
            self.logger.critical(f"Failed to initialize database: {e}")
            self.logger.critical(traceback.format_exc())
            raise

    @staticmethod
    def available_extensions() -> list[str]:
        """
        Get the names of all extensions in the cogs directory.

        Both modules (`bot/cogs/name.py`) and packages (`bot/cogs/name/__init__.py`) are supported.
        Names starting with an underscore are skipped.

        Returns:
            Sorted list of extension names (without the `bot.cogs.` prefix)
        """
        return sorted(
            module.name for module in pkgutil.iter_modules([str(COGS_DIR)]) if not module.name.startswith("_")
        )

    async def _load_extensions(self) -> None:
        """Load all extension cogs from the cogs directory."""
        if not COGS_DIR.exists():
            self.logger.warning(f"Cogs directory not found: {COGS_DIR}")
            return

        # Get list of cogs to ignore
        ignored_cogs = self.config.get_ignored_cogs_list()
        if ignored_cogs:
            self.logger.info(f"Ignoring cogs: {', '.join(ignored_cogs)}")

        loaded = 0
        failed = 0

        for name in self.available_extensions():
            # Check if this cog should be ignored
            if name in ignored_cogs:
                self.logger.info(f"Skipping ignored cog: {name}")
                continue

            cog_name = f"{COGS_PACKAGE}.{name}"
            try:
                await self.load_extension(cog_name)
                self.logger.info(f"Loaded extension: {cog_name}")
                loaded += 1
            except Exception as e:
                self.logger.error(f"Failed to load extension {cog_name}: {e}")
                self.logger.error(traceback.format_exc())
                failed += 1

        self.logger.info(f"Extension loading complete: {loaded} loaded, {failed} failed")

    async def _sync_dev_guild(self) -> None:
        """Copy global commands to the dev guild and sync them there."""
        try:
            guild = discord.Object(id=self.config.dev_guild_id)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            self.logger.info(f"Synced {len(synced)} commands to dev guild {self.config.dev_guild_id}")
        except discord.HTTPException as e:
            self.logger.error(f"Failed to sync dev guild commands: {e}")

    async def on_ready(self) -> None:
        """Called when the bot is ready and connected to Discord."""
        if self._is_ready:
            self.logger.info("Bot reconnected")
            return

        self._is_ready = True
        self.start_time = time.time()

        self.logger.info("=" * 50)
        self.logger.info("Bot is ready!")
        self.logger.info(f"Logged in as: {self.user.name} (ID: {self.user.id})")
        self.logger.info(f"Discord.py version: {discord.__version__}")
        self.logger.info(f"Python version: {sys.version.split()[0]}")
        self.logger.info(f"Event loop: {type(asyncio.get_running_loop()).__module__}")
        self.logger.info(f"Guilds: {len(self.guilds)}")
        self.logger.info(f"Users: {len(self.users)}")
        self.logger.info("=" * 50)

    # ------------------------------------------------------------------
    # Presence
    # ------------------------------------------------------------------

    def _build_activity(self) -> discord.BaseActivity | None:
        """Build the bot activity from the config."""
        if not self.config.enable_presence_update:
            return None

        text = self.config.presence_text
        presence_type = self.config.presence_type

        if presence_type == PresenceType.CUSTOM:
            return discord.CustomActivity(name=text)

        if presence_type == PresenceType.STREAMING:
            if self.config.presence_url:
                return discord.Streaming(name=text, url=self.config.presence_url)
            self.logger.warning("PRESENCE_TYPE=streaming requires PRESENCE_URL, falling back to 'playing'")
            presence_type = PresenceType.PLAYING

        return discord.Activity(type=discord.ActivityType[presence_type.value], name=text)

    def _build_status(self) -> discord.Status:
        """Build the bot status from the config."""
        status_map = {
            PresenceStatus.ONLINE: discord.Status.online,
            PresenceStatus.IDLE: discord.Status.idle,
            PresenceStatus.DND: discord.Status.dnd,
            PresenceStatus.INVISIBLE: discord.Status.invisible,
        }
        return status_map[self.config.presence_status]

    # ------------------------------------------------------------------
    # Rate limiting
    # ------------------------------------------------------------------

    @staticmethod
    def _rate_limit_key(obj: discord.Message | discord.Interaction) -> int:
        """Rate limit bucket key: the user who invoked the command."""
        return obj.author.id if isinstance(obj, discord.Message) else obj.user.id

    def check_rate_limit(self, obj: discord.Message | discord.Interaction) -> float | None:
        """
        Consume one use of the global per-user rate limit.

        Args:
            obj: The message (prefix commands) or interaction (app commands)

        Returns:
            Seconds to wait if the user is rate limited, otherwise None
        """
        if self.rate_limiter is None:
            return None
        return self.rate_limiter.update_rate_limit(obj)

    async def _global_rate_limit_check(self, ctx: commands.Context) -> bool:
        """Global check applying the per-user rate limit to prefix commands."""
        retry_after = self.check_rate_limit(ctx.message)
        if retry_after is not None:
            raise commands.CommandOnCooldown(self.rate_limit_cooldown, retry_after, commands.BucketType.user)
        return True

    # ------------------------------------------------------------------
    # Prefix command events
    # ------------------------------------------------------------------

    async def on_command(self, ctx: commands.Context) -> None:
        """
        Called when a command is invoked.

        Args:
            ctx: Command context
        """
        if self.config.enable_command_logging:
            self.logger.info(
                f"Command '{ctx.command.qualified_name}' invoked by {ctx.author} "
                f"in {ctx.guild.name if ctx.guild else 'DM'}"
            )

    async def on_command_completion(self, ctx: commands.Context) -> None:
        """
        Called when a command completes successfully.

        Args:
            ctx: Command context
        """
        if self.config.enable_command_logging and self.db:
            await self._log_command(ctx, success=True)

    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        """
        Global command error handler.

        Args:
            ctx: Command context
            error: The error that occurred
        """
        if isinstance(error, commands.CommandNotFound):
            return  # Ignore command not found errors

        # Let commands and cogs with their own error handler deal with it
        if ctx.command and ctx.command.has_error_handler():
            return
        if ctx.cog and ctx.cog.has_error_handler():
            return

        if self.config.enable_command_logging and self.db:
            await self._log_command(ctx, success=False, error=error)

        if isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(f"❌ Missing required argument: `{error.param.name}`")
        elif isinstance(error, commands.UserInputError):
            await ctx.send(f"❌ {error}")
        elif isinstance(error, commands.MissingPermissions):
            await ctx.send(
                f"❌ You don't have permission to use this command. "
                f"Required: {', '.join(error.missing_permissions)}"
            )
        elif isinstance(error, commands.BotMissingPermissions):
            await ctx.send(f"❌ I don't have the required permissions. Missing: {', '.join(error.missing_permissions)}")
        elif isinstance(error, commands.CommandOnCooldown):
            await ctx.send(f"⏰ This command is on cooldown. Try again in {error.retry_after:.1f} seconds.")
        elif isinstance(error, commands.NoPrivateMessage):
            await ctx.send("❌ This command can't be used in DMs.")
        elif isinstance(error, (commands.NotOwner, commands.DisabledCommand)):
            return  # Don't reveal owner-only or disabled commands
        elif isinstance(error, commands.CheckFailure):
            await ctx.send("❌ You can't use this command.")
        else:
            # Unexpected error: unwrap CommandInvokeError to get the original exception
            original = getattr(error, "original", error)
            self.logger.error(f"Command error in {ctx.command}: {original}", exc_info=original)
            if self.config.enable_error_reporting and self.db:
                await self.log_error(original, ctx=ctx)
            await ctx.send("❌ An unexpected error occurred while executing the command.")

    # ------------------------------------------------------------------
    # App command events (errors are handled in BotCommandTree.on_error)
    # ------------------------------------------------------------------

    async def on_app_command_completion(
        self, interaction: discord.Interaction, command: app_commands.Command | app_commands.ContextMenu
    ) -> None:
        """
        Called when an app command (slash command or context menu) completes successfully.

        Args:
            interaction: The interaction
            command: The command that was invoked
        """
        if self.config.enable_command_logging:
            self.logger.info(
                f"App command '{command.qualified_name}' invoked by {interaction.user} "
                f"in {interaction.guild.name if interaction.guild else 'DM'}"
            )
            if self.db:
                await self.log_app_command(interaction, command, success=True)

    # ------------------------------------------------------------------
    # Database logging
    # ------------------------------------------------------------------

    async def _log_command(
        self,
        ctx: commands.Context,
        success: bool = True,
        error: Exception | None = None,
    ) -> None:
        """
        Log prefix command usage to database.

        Args:
            ctx: Command context
            success: Whether command executed successfully
            error: Optional error if command failed
        """
        try:
            command_log = CommandLog(
                guild_id=ctx.guild.id if ctx.guild else None,
                channel_id=ctx.channel.id,
                user_id=ctx.author.id,
                command_name=ctx.command.qualified_name if ctx.command else "unknown",
                command_args=(
                    ctx.message.content[len(ctx.prefix) + len(ctx.invoked_with) :].strip()
                    if ctx.prefix and ctx.invoked_with
                    else None
                ),
                is_slash_command=False,
                success=success,
                error_message=str(error) if error else None,
                execution_time=(discord.utils.utcnow() - ctx.message.created_at).total_seconds(),
            )
            await self.db.create(command_log)
        except Exception as e:
            self.logger.error(f"Failed to log command: {e}")

    async def log_app_command(
        self,
        interaction: discord.Interaction,
        command: app_commands.Command | app_commands.ContextMenu,
        success: bool = True,
        error: Exception | None = None,
    ) -> None:
        """
        Log app command usage to database.

        Args:
            interaction: The interaction
            command: The command that was invoked
            success: Whether command executed successfully
            error: Optional error if command failed
        """
        try:
            options = " ".join(f"{name}={value}" for name, value in interaction.namespace)
            command_log = CommandLog(
                guild_id=interaction.guild_id,
                channel_id=interaction.channel_id or 0,
                user_id=interaction.user.id,
                command_name=command.qualified_name,
                command_args=options or None,
                is_slash_command=True,
                success=success,
                error_message=str(error) if error else None,
                execution_time=(discord.utils.utcnow() - interaction.created_at).total_seconds(),
            )
            await self.db.create(command_log)
        except Exception as e:
            self.logger.error(f"Failed to log app command: {e}")

    async def log_error(
        self,
        error: BaseException,
        ctx: commands.Context | None = None,
        interaction: discord.Interaction | None = None,
    ) -> None:
        """
        Log error to database.

        Args:
            error: The error that occurred
            ctx: Optional command context
            interaction: Optional interaction
        """
        try:
            if ctx:
                guild_id = ctx.guild.id if ctx.guild else None
                channel_id = ctx.channel.id
                user_id = ctx.author.id
                command_name = ctx.command.qualified_name if ctx.command else None
            elif interaction:
                guild_id = interaction.guild_id
                channel_id = interaction.channel_id
                user_id = interaction.user.id
                command_name = interaction.command.qualified_name if interaction.command else None
            else:
                guild_id = channel_id = user_id = command_name = None

            error_log = ErrorLog(
                guild_id=guild_id,
                channel_id=channel_id,
                user_id=user_id,
                command_name=command_name,
                error_type=type(error).__name__,
                error_message=str(error),
                traceback="".join(traceback.format_exception(type(error), error, error.__traceback__)),
            )
            await self.db.create(error_log)
        except Exception as e:
            self.logger.error(f"Failed to log error: {e}")

    # ------------------------------------------------------------------
    # Health check
    # ------------------------------------------------------------------

    @tasks.loop(seconds=30)
    async def _healthcheck_heartbeat(self) -> None:
        """Touch the health check file while the bot is connected, so Docker can detect a hung bot."""
        if self.is_ready() and not self.is_closed() and math.isfinite(self.latency):
            Path(self.config.healthcheck_file).touch()

    @_healthcheck_heartbeat.before_loop
    async def _before_healthcheck_heartbeat(self) -> None:
        await self.wait_until_ready()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def close(self) -> None:
        """Close bot and cleanup resources."""
        self.logger.info("Shutting down bot...")

        self._healthcheck_heartbeat.cancel()

        # Close bot connection
        await super().close()

        # Close database connection after the bot is closed, so running commands can still finish their queries
        if self.db:
            await self.db.close()

        self.logger.info("Bot shutdown complete")

    async def start(self, token: str | None = None, *args: Any, **kwargs: Any) -> None:
        """
        Start the bot asynchronously.

        This method calls the superclass's start method. It is an async method
        and must be awaited. It does not handle the event loop for you.

        Use this method if:
        - You are already running inside an asyncio event loop.
        - You need to run other async tasks alongside the bot.
        - You want full control over the event loop execution.

        Args:
            token: Discord bot token (uses config if not provided)
            *args: Additional arguments passed to super().start()
            **kwargs: Additional keyword arguments passed to super().start()
        """
        token = token or self.config.discord_token
        if not token:
            raise ValueError("No Discord token found in config or arguments.")

        await super().start(token, *args, **kwargs)

    async def _runner(self, token: str | None) -> None:
        """Start the bot and make sure it's closed afterwards."""
        async with self:
            await self.start(token)

    def run_with_asyncio(self, token: str | None = None) -> None:
        """
        Run the bot using asyncio.run(), always with the default asyncio event loop.

        This method creates a new asyncio event loop and runs the start() method
        inside it. It handles KeyboardInterrupt and logs fatal errors.

        Use this method if:
        - You don't want uvloop to be used, even when it's installed.
        - You want specific error handling wrapper around the start process provided here.

        Args:
            token: Discord bot token (uses config if not provided)
        """
        try:
            asyncio.run(self._runner(token))
        except KeyboardInterrupt:
            self.logger.info("Received keyboard interrupt")
        except Exception as e:
            self.logger.critical(f"Fatal error: {e}")
            self.logger.critical(traceback.format_exc())
            raise

    def run(self, token: str | None = None, *args: Any, **kwargs: Any) -> None:
        """
        Run the bot, blocking until it's stopped.

        This is the RECOMMENDED way to start the bot for most users.
        It handles the event loop, Ctrl+C, and cleanup automatically, and uses
        uvloop (a faster event loop) when it's installed and USE_UVLOOP is enabled.

        Use this method if:
        - You are starting the bot as a standalone application.
        - You don't need to manage the event loop yourself.

        Args:
            token: Discord bot token (uses config if not provided)
            *args: Additional arguments passed to super().run() when uvloop isn't used
            **kwargs: Additional keyword arguments passed to super().run() when uvloop isn't used
        """
        token = token or self.config.discord_token
        if not token:
            raise ValueError("No Discord token found in config or arguments.")

        if uvloop is None or not self.config.use_uvloop:
            # log_handler=None: logging is already configured, otherwise discord.py adds a second handler
            kwargs.setdefault("log_handler", None)
            super().run(token, *args, **kwargs)
            return

        try:
            uvloop.run(self._runner(token))
        except KeyboardInterrupt:
            # Same behaviour as discord.py's run(): exit quietly on Ctrl+C
            pass

    @property
    def uptime(self) -> float | None:
        """
        Get bot uptime in seconds.

        Returns:
            Uptime in seconds or None if not started
        """
        if self.start_time:
            return time.time() - self.start_time
        return None
