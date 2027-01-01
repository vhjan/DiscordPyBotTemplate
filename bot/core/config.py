"""
Configuration management using Pydantic settings.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/vhjan
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings as PydanticBaseSettings
from pydantic_settings import NoDecode, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

from .. import __version__


class CaseInsensitiveStrEnum(StrEnum):
    """String enum that ignores case when looking up values, so both `LOG_LEVEL=info` and `LOG_LEVEL=INFO` work."""

    @classmethod
    def _missing_(cls, value: object) -> CaseInsensitiveStrEnum | None:
        if isinstance(value, str):
            for member in cls:
                if member.value.lower() == value.strip().lower():
                    return member
        return None


class Environment(CaseInsensitiveStrEnum):
    """Environment types."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class LogLevel(CaseInsensitiveStrEnum):
    """Logging levels."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class PresenceType(CaseInsensitiveStrEnum):
    """Bot presence types."""

    PLAYING = "playing"
    WATCHING = "watching"
    LISTENING = "listening"
    STREAMING = "streaming"
    COMPETING = "competing"
    CUSTOM = "custom"  # Shows PRESENCE_TEXT as a custom status, without a "Playing"/"Watching" prefix


class PresenceStatus(CaseInsensitiveStrEnum):
    """Bot status types."""

    ONLINE = "online"
    IDLE = "idle"
    DND = "dnd"
    INVISIBLE = "invisible"


class DatabaseType(CaseInsensitiveStrEnum):
    """Database types."""

    SQLITE = "sqlite"
    POSTGRESQL = "postgresql"


DEFAULT_SQLITE_URL = "sqlite+aiosqlite:///data/bot.db"
# Options asyncpg accepts as text in the query string of DATABASE_URL (`sslmode` is converted to `ssl`)
POSTGRES_URL_OPTIONS = {
    "gsslib",
    "host",
    "krbsrvname",
    "passfile",
    "port",
    "prepared_statement_cache_size",
    "service",
    "servicefile",
    "ssl",
    "target_session_attrs",
}


class BaseSettings(PydanticBaseSettings):
    @field_validator("*", mode="before")
    @classmethod
    def empty_str_to_default(cls, v, info: ValidationInfo):
        """Treat empty values in .env (e.g. `DEV_GUILD_ID=`) as "not set" and fall back to the field default."""
        if v == "" and info.field_name:
            return cls.model_fields[info.field_name].get_default(call_default_factory=True)
        return v


class BotConfig(BaseSettings):
    """Bot configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        # Validation errors are printed on startup, don't let them expose the token or database password
        hide_input_in_errors=True,
    )

    # Discord Configuration
    # repr=False: keep secrets out of logs and tracebacks when the config is printed
    discord_token: str | None = Field(default=None, repr=False, description="Discord bot token")
    discord_prefix: str = Field(default="!", description="Command prefix")
    # NoDecode: parse the comma-separated value ourselves instead of expecting JSON
    owner_ids: Annotated[set[int], NoDecode] = Field(
        default_factory=set,
        description="Comma-separated user IDs allowed to use owner commands (defaults to the application owner/team)",
    )

    # Bot Settings
    bot_name: str = Field(default="MyDiscordBot", description="Bot name")
    bot_version: str = Field(default=__version__, description="Bot version")
    environment: Environment = Field(default=Environment.DEVELOPMENT, description="Environment")
    ignored_cogs: str = Field(default="", description="Comma-separated list of cogs to ignore")
    use_uvloop: bool = Field(default=True, description="Use uvloop as event loop when installed (not on Windows)")

    # Privileged Intents (must also be enabled in the Discord Developer Portal)
    intent_members: bool = Field(default=True, description="Enable the privileged members intent")
    intent_message_content: bool = Field(default=True, description="Enable the privileged message content intent")
    intent_presences: bool = Field(default=False, description="Enable the privileged presences intent")

    # Database Configuration
    database_type: DatabaseType = Field(default=DatabaseType.SQLITE, description="Database type")
    database_url: str | None = Field(
        default=None,
        repr=False,
        description="Database connection URL (built from POSTGRES_* or defaulting to SQLite when not set)",
    )
    database_migrations: bool = Field(
        default=False,
        description="Run Alembic migrations on startup instead of creating missing tables with create_all",
    )

    log_retention_days: int = Field(
        default=0, ge=0, description="Delete command and error logs older than this many days (0 = keep forever)"
    )

    # PostgreSQL specific
    postgres_user: str | None = Field(default=None, description="PostgreSQL username")
    postgres_password: str | None = Field(default=None, repr=False, description="PostgreSQL password")
    postgres_db: str | None = Field(default=None, description="PostgreSQL database name")
    postgres_host: str = Field(default="postgres", description="PostgreSQL host")
    postgres_port: int = Field(default=5432, ge=1, le=65535, description="PostgreSQL port")

    # Logging Configuration
    log_level: LogLevel = Field(default=LogLevel.INFO, description="Logging level")
    log_to_file: bool = Field(default=True, description="Enable file logging")
    log_file_path: str = Field(default="logs/bot.log", description="Log file path")
    log_max_bytes: int = Field(default=10485760, ge=0, description="Max log file size (10MB)")
    log_backup_count: int = Field(default=5, ge=0, description="Number of backup log files")

    # Feature Flags
    enable_command_logging: bool = Field(default=True, description="Enable command logging")
    enable_error_reporting: bool = Field(default=True, description="Enable error reporting")
    enable_presence_update: bool = Field(default=True, description="Enable presence updates")

    # Bot Presence
    presence_type: PresenceType = Field(default=PresenceType.PLAYING, description="Bot activity type")
    presence_text: str = Field(default="with commands | !help", description="Bot activity text")
    presence_status: PresenceStatus = Field(default=PresenceStatus.ONLINE, description="Bot status")
    presence_url: str | None = Field(default=None, description="Twitch/YouTube URL, required for streaming presence")

    # Development Settings
    debug_mode: bool = Field(default=False, description="Enable debug mode")
    dev_guild_id: int | None = Field(default=None, description="Development guild ID")

    # Rate Limiting
    max_commands_per_minute: int = Field(
        default=20, ge=0, description="Max commands per minute per user, across all commands (0 = unlimited)"
    )

    # Health Check
    healthcheck_file: str | None = Field(
        default=None, description="File the bot touches periodically while connected (used by Docker HEALTHCHECK)"
    )

    # Timezone
    timezone: str = Field(default="UTC", description="Bot timezone (IANA name, e.g. Europe/Brussels)")

    @field_validator("owner_ids", mode="before")
    @classmethod
    def parse_owner_ids(cls, v):
        """Allow `OWNER_IDS=123,456` in addition to JSON lists."""
        if isinstance(v, str):
            return {int(part) for part in v.split(",") if part.strip()}
        if isinstance(v, int):
            return {v}
        return v

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str) -> str:
        """Make sure the timezone is a valid IANA timezone name."""
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError) as e:
            raise ValueError(f"Unknown timezone: {v!r}") from e
        return v

    @model_validator(mode="after")
    def build_database_url(self) -> BotConfig:
        """Validate DATABASE_URL and normalize it to use the async drivers, or build it from the other settings."""
        url: URL | None = None
        if self.database_url:
            try:
                url = make_url(self.database_url)
            except ArgumentError:
                raise ValueError("DATABASE_URL is not a valid database URL") from None

        if self.database_type == DatabaseType.POSTGRESQL:
            url = self._build_postgres_url(url)
        elif url is None:
            url = make_url(DEFAULT_SQLITE_URL)
        elif url.get_backend_name() != "sqlite":
            # Falling back to SQLite here would silently store data in the wrong database
            raise ValueError(f"DATABASE_URL is a {url.drivername} URL, but DATABASE_TYPE is sqlite")
        else:
            url = self._set_async_driver(url, "sqlite+aiosqlite")

        self.database_url = url.render_as_string(hide_password=False)
        return self

    @staticmethod
    def _set_async_driver(url: URL, drivername: str) -> URL:
        """Use the async driver if the URL has none, and reject other drivers (they'd only fail on startup)."""
        if "+" in url.drivername and url.drivername != drivername:
            raise ValueError(f"DATABASE_URL uses the unsupported driver {url.drivername}, use {drivername} instead")
        return url.set(drivername=drivername)

    def _build_postgres_url(self, url: URL | None) -> URL:
        """Normalize a PostgreSQL DATABASE_URL, or build one from the POSTGRES_* settings."""
        # A SQLite URL is ignored, so switching databases only requires changing DATABASE_TYPE
        if url is None or url.get_backend_name() == "sqlite":
            if not (self.postgres_user and self.postgres_password and self.postgres_db):
                raise ValueError(
                    "DATABASE_TYPE=postgresql requires either a postgresql DATABASE_URL or "
                    "POSTGRES_USER, POSTGRES_PASSWORD and POSTGRES_DB"
                )
            # URL.create escapes special characters in the password
            return URL.create(
                "postgresql+asyncpg",
                username=self.postgres_user,
                password=self.postgres_password,
                host=self.postgres_host,
                port=self.postgres_port,
                database=self.postgres_db,
            )

        # Hosting providers often hand out postgres:// URLs, which SQLAlchemy doesn't recognize
        if url.drivername == "postgres":
            url = url.set(drivername="postgresql")
        elif url.get_backend_name() != "postgresql":
            raise ValueError(f"DATABASE_URL is a {url.drivername} URL, but DATABASE_TYPE is postgresql")
        url = self._set_async_driver(url, "postgresql+asyncpg")

        # asyncpg calls the libpq option `sslmode` just `ssl`
        if "sslmode" in url.query:
            sslmode = url.query["sslmode"]
            url = url.difference_update_query(["sslmode"]).update_query_pairs([("ssl", str(sslmode))])

        # Part of the URLs of some providers (e.g. Neon), but asyncpg has no channel binding. `sslmode` still applies.
        url = url.difference_update_query(["channel_binding"])

        # asyncpg raises a confusing TypeError for options it doesn't know
        unsupported = sorted(set(url.query) - POSTGRES_URL_OPTIONS)
        if unsupported:
            raise ValueError(f"DATABASE_URL has options that asyncpg doesn't support, remove: {', '.join(unsupported)}")
        return url

    @property
    def is_production(self) -> bool:
        """Check if running in production."""
        return self.environment == Environment.PRODUCTION

    @property
    def is_development(self) -> bool:
        """Check if running in development."""
        return self.environment == Environment.DEVELOPMENT

    @property
    def is_staging(self) -> bool:
        """Check if running in staging."""
        return self.environment == Environment.STAGING

    @property
    def tzinfo(self) -> ZoneInfo:
        """The configured timezone as a tzinfo object, e.g. for `datetime.now(config.tzinfo)`."""
        return ZoneInfo(self.timezone)

    def get_ignored_cogs_list(self) -> list[str]:
        """
        Get list of cogs to ignore on startup.

        Returns:
            List of cog names to ignore
        """
        if not self.ignored_cogs:
            return []
        return [cog.strip() for cog in self.ignored_cogs.split(",") if cog.strip()]

    def get_intents(self) -> dict[str, bool]:
        """Get Discord intents configuration."""
        return {
            "guilds": True,
            "members": self.intent_members,  # Privileged
            "moderation": True,  # Bans and audit log events
            "expressions": True,  # Emojis, stickers and soundboard sounds
            "integrations": True,
            "webhooks": True,
            "invites": True,
            "voice_states": True,
            "presences": self.intent_presences,  # Privileged
            "messages": True,
            "reactions": True,
            "typing": False,
            "message_content": self.intent_message_content,  # Privileged, required for prefix commands
        }
