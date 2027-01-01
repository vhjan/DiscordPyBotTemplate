"""
Core Discord bot implementation.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/vhjan
"""

from __future__ import annotations

import asyncio
import contextlib
import math
import pkgutil
import signal
import sys
import time
import traceback
from collections.abc import Callable, Coroutine
from datetime import timedelta
from pathlib import Path
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands, tasks

from bot.core.config import BotConfig, PresenceStatus, PresenceType
from bot.core.tree import BotCommandTree
from bot.database.manager import DatabaseManager
from bot.database.models import CommandLog, ErrorLog, GuildConfig, utcnow
from bot.utils.logger import setup_logging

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
        self.logger = setup_logging(self.config)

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
        self._shutdown_task: asyncio.Task[None] | None = None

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
        prefix = self.config.discord_prefix

        if message.guild:
            # Replaces the default prefix, servers often change it because another bot uses the same one
            prefix = await self.get_guild_prefix(message.guild.id) or prefix

        # Mentioning the bot always works, in case someone forgets the prefix
        return commands.when_mentioned_or(prefix)(bot, message)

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
                guild_config = await self.db.get(GuildConfig, guild_id)
                prefix = guild_config.prefix if guild_config else None
            except Exception:
                self.logger.exception("Error fetching guild prefix")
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

        guild_config = await self.db.get(GuildConfig, guild_id) or GuildConfig(
            guild_id=guild_id, timezone=self.config.timezone
        )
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
        if self.config.log_retention_days:
            self._delete_old_logs.start()

        self.logger.info("Setup hook completed")

    async def _initialize_database(self) -> None:
        """Initialize database connection."""
        self.db = DatabaseManager(self.config, self.logger)
        await self.db.initialize()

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
            except Exception:
                self.logger.exception(f"Failed to load extension {cog_name}")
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
        if ctx.interaction:
            return True  # Hybrid command used as slash command: already counted by BotCommandTree
        retry_after = self.check_rate_limit(ctx.message)
        if retry_after is not None:
            raise commands.CommandOnCooldown(self.rate_limit_cooldown, retry_after, commands.BucketType.user)
        return True

    # ------------------------------------------------------------------
    # Prefix command events
    # ------------------------------------------------------------------

    async def invoke(self, ctx: commands.Context, /) -> None:
        """
        Invoke a prefix command, and remember when it started to measure its execution time.

        Args:
            ctx: Command context
        """
        ctx.started_at = time.perf_counter()
        await super().invoke(ctx)

    # Hybrid commands used as slash commands trigger both the prefix command events below and the app command
    # events. They're logged as app commands, so the prefix command events skip them (ctx.interaction is set).

    async def on_command(self, ctx: commands.Context) -> None:
        """
        Called when a command is invoked.

        Args:
            ctx: Command context
        """
        if self.config.enable_command_logging and not ctx.interaction:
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
        if self.config.enable_command_logging and self.db and not ctx.interaction:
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
        has_own_handler = bool(
            (ctx.command and ctx.command.has_error_handler()) or (ctx.cog and ctx.cog.has_error_handler())
        )

        # Hybrid command used as slash command, that failed with an app command error
        if isinstance(error, commands.HybridCommandError) and ctx.interaction and not has_own_handler:
            # discord.py only calls these handlers (e.g. cog_app_command_error) for regular slash commands
            if isinstance(ctx.interaction.command, app_commands.Command):
                await ctx.interaction.command._invoke_error_handlers(ctx.interaction, error.original)
            await self.tree.on_error(ctx.interaction, error.original)
            return

        if self.config.enable_command_logging and self.db:
            if ctx.interaction and ctx.interaction.command:
                await self.log_app_command(ctx.interaction, ctx.interaction.command, success=False, error=error)
            else:
                await self._log_command(ctx, success=False, error=error)

        if has_own_handler:
            return

        if isinstance(error, (commands.NotOwner, commands.DisabledCommand)) and not ctx.interaction:
            return  # Don't reveal owner-only or disabled commands

        if isinstance(error, commands.MissingRequiredArgument):
            message = f"❌ Missing required argument: `{error.param.name}`"
        elif isinstance(error, commands.UserInputError):
            message = f"❌ {error}"
        elif isinstance(error, commands.MissingPermissions):
            message = (
                f"❌ You don't have permission to use this command. Required: {', '.join(error.missing_permissions)}"
            )
        elif isinstance(error, commands.BotMissingPermissions):
            message = f"❌ I don't have the required permissions. Missing: {', '.join(error.missing_permissions)}"
        elif isinstance(error, commands.CommandOnCooldown):
            message = f"⏰ This command is on cooldown. Try again in {error.retry_after:.1f} seconds."
        elif isinstance(error, commands.NoPrivateMessage):
            message = "❌ This command can't be used in DMs."
        elif isinstance(error, (commands.CheckFailure, commands.DisabledCommand)):
            message = "❌ You can't use this command."
        else:
            # Unexpected error: unwrap CommandInvokeError to get the original exception
            original = getattr(error, "original", error)
            self.logger.error(f"Command error in {ctx.command}: {original}", exc_info=original)
            if self.config.enable_error_reporting and self.db:
                await self.log_error(original, ctx=ctx)
            message = "❌ An unexpected error occurred while executing the command."

        # The bot may not be allowed to send messages in this channel.
        # ephemeral only applies to hybrid commands used as slash command.
        with contextlib.suppress(discord.HTTPException):
            await ctx.send(message, ephemeral=True)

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

    @staticmethod
    def _elapsed(started_at: float | None) -> float | None:
        """Seconds since a `time.perf_counter()` value, or None if the command never started running."""
        return time.perf_counter() - started_at if started_at is not None else None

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
                execution_time=self._elapsed(getattr(ctx, "started_at", None)),
            )
            await self.db.create(command_log)
        except Exception:
            self.logger.exception("Failed to log command")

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
                execution_time=self._elapsed(interaction.extras.get("started_at")),
            )
            await self.db.create(command_log)
        except Exception:
            self.logger.exception("Failed to log app command")

    async def log_error(
        self,
        error: BaseException,
        ctx: commands.Context | None = None,
        interaction: discord.Interaction | None = None,
        source: str | None = None,
    ) -> None:
        """
        Log error to database.

        Args:
            error: The error that occurred
            ctx: Optional command context
            interaction: Optional interaction
            source: Where the error happened when it isn't in a command, e.g. the name of an event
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
                guild_id = channel_id = user_id = None
                command_name = source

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
        except Exception:
            self.logger.exception("Failed to log error")

    # ------------------------------------------------------------------
    # Event errors
    # ------------------------------------------------------------------

    async def on_error(self, event_method: str, /, *args: Any, **kwargs: Any) -> None:
        """
        Called when an event listener raises an exception.

        Args:
            event_method: Name of the event, e.g. `on_message`
            *args: Arguments of the event
            **kwargs: Keyword arguments of the event
        """
        error = sys.exc_info()[1]
        self.logger.error(f"Error in event listener '{event_method}': {error}", exc_info=error)

        if error and self.config.enable_error_reporting and self.db:
            await self.log_error(error, source=event_method)

    # ------------------------------------------------------------------
    # Background tasks
    # ------------------------------------------------------------------

    @tasks.loop(hours=24)
    async def _delete_old_logs(self) -> None:
        """Delete command and error logs older than LOG_RETENTION_DAYS, on startup and then daily."""
        if not self.db:
            return
        try:
            deleted = await self.db.delete_logs_before(utcnow() - timedelta(days=self.config.log_retention_days))
        except Exception:
            self.logger.exception("Failed to delete old logs")  # Try again tomorrow instead of stopping the task
        else:
            if deleted:
                self.logger.info(f"Deleted {deleted} logs older than {self.config.log_retention_days} days")

    @tasks.loop(seconds=30)
    async def _healthcheck_heartbeat(self) -> None:
        """Touch the health check file while the bot is connected, so Docker can detect a hung bot."""
        if self.is_ready() and not self.is_closed() and math.isfinite(self.latency):
            Path(self.config.healthcheck_file).touch()  # noqa: ASYNC240 (too fast to matter)

    @_healthcheck_heartbeat.before_loop
    async def _before_healthcheck_heartbeat(self) -> None:
        await self.wait_until_ready()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def close(self) -> None:
        """Close the bot and clean up resources. Safe to call more than once."""
        if self._shutdown_task is None:
            self._shutdown_task = asyncio.create_task(self._shutdown())
        # shield: finish the cleanup, even if the command or task that called close() is cancelled
        await asyncio.shield(self._shutdown_task)

    async def __aexit__(self, *args: Any) -> None:
        """Close the bot at the end of `async with bot`, and wait until the database is closed too."""
        # discord.py only waits for its own part when close() was already called, e.g. by /admin shutdown
        await self.close()

    async def _shutdown(self) -> None:
        """Disconnect from Discord and close the database."""
        self.logger.info("Shutting down bot...")

        self._healthcheck_heartbeat.cancel()
        self._delete_old_logs.cancel()

        try:
            await super().close()
        finally:
            # After the bot is closed, so running commands can still finish their queries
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

    async def _runner(self, token: str) -> None:
        """Start the bot and make sure it's completely closed afterwards, also on SIGTERM."""
        loop = asyncio.get_running_loop()
        main_task = asyncio.current_task()
        assert main_task is not None
        terminated = False

        def on_sigterm() -> None:
            nonlocal terminated
            self.logger.info("Received SIGTERM")
            if terminated or self._shutdown_task:
                return  # Already shutting down, cancelling again would interrupt the cleanup
            terminated = True
            main_task.cancel()

        # Sent by `docker stop` and systemd. Without a handler, the process is killed without any cleanup.
        # Not supported on Windows, or outside the main thread.
        with contextlib.suppress(NotImplementedError, RuntimeError, ValueError):
            loop.add_signal_handler(signal.SIGTERM, on_sigterm)

        async with self:
            try:
                await self.start(token)
            except asyncio.CancelledError:
                if not terminated:
                    raise

    def _run(self, runner: Callable[[Coroutine[Any, Any, None]], None], token: str | None) -> None:
        """Run the bot with the given event loop runner until it's stopped."""
        token = token or self.config.discord_token
        if not token:
            raise ValueError("No Discord token found, set DISCORD_TOKEN in your .env file.")

        # Same behaviour as discord.py's run(): exit quietly on Ctrl+C
        with contextlib.suppress(KeyboardInterrupt):
            runner(self._runner(token))

    def run_with_asyncio(self, token: str | None = None) -> None:
        """
        Run the bot with the default asyncio event loop, even when uvloop is installed and enabled.

        Args:
            token: Discord bot token (uses config if not provided)
        """
        self._run(asyncio.run, token)

    def run(self, token: str | None = None) -> None:
        """
        Run the bot, blocking until it's stopped.

        This is the RECOMMENDED way to start the bot for most users.
        It handles the event loop, Ctrl+C, SIGTERM, and cleanup automatically, and uses
        uvloop (a faster event loop) when it's installed and USE_UVLOOP is enabled.

        Use this method if:
        - You are starting the bot as a standalone application.
        - You don't need to manage the event loop yourself.

        Args:
            token: Discord bot token (uses config if not provided)
        """
        use_uvloop = uvloop is not None and self.config.use_uvloop
        self._run(uvloop.run if use_uvloop else asyncio.run, token)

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
