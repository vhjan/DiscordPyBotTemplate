"""
Configuration management using Pydantic settings.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings as PydanticBaseSettings
from pydantic_settings import NoDecode, SettingsConfigDict
from sqlalchemy.engine import URL

from .. import __version__


class Environment(StrEnum):
    """Environment types."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class LogLevel(StrEnum):
    """Logging levels."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class PresenceType(StrEnum):
    """Bot presence types."""

    PLAYING = "playing"
    WATCHING = "watching"
    LISTENING = "listening"
    STREAMING = "streaming"
    COMPETING = "competing"
    CUSTOM = "custom"  # Shows PRESENCE_TEXT as a custom status, without a "Playing"/"Watching" prefix


class PresenceStatus(StrEnum):
    """Bot status types."""

    ONLINE = "online"
    IDLE = "idle"
    DND = "dnd"
    INVISIBLE = "invisible"


class DatabaseType(StrEnum):
    """Database types."""

    SQLITE = "sqlite"
    POSTGRESQL = "postgresql"


DEFAULT_SQLITE_URL = "sqlite+aiosqlite:///data/bot.db"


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
    )

    # Discord Configuration
    discord_token: str | None = Field(default=None, description="Discord bot token")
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
        description="Database connection URL (built from POSTGRES_* or defaulting to SQLite when not set)",
    )
    database_migrations: bool = Field(
        default=False,
        description="Run Alembic migrations on startup instead of creating missing tables with create_all",
    )

    # PostgreSQL specific
    postgres_user: str | None = Field(default=None, description="PostgreSQL username")
    postgres_password: str | None = Field(default=None, description="PostgreSQL password")
    postgres_db: str | None = Field(default=None, description="PostgreSQL database name")
    postgres_host: str = Field(default="postgres", description="PostgreSQL host")
    postgres_port: int = Field(default=5432, description="PostgreSQL port")

    # Logging Configuration
    log_level: LogLevel = Field(default=LogLevel.INFO, description="Logging level")
    log_to_file: bool = Field(default=True, description="Enable file logging")
    log_file_path: str = Field(default="logs/bot.log", description="Log file path")
    log_max_bytes: int = Field(default=10485760, description="Max log file size (10MB)")
    log_backup_count: int = Field(default=5, description="Number of backup log files")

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
        """Build the PostgreSQL URL from POSTGRES_* settings, or normalize the SQLite URL to use aiosqlite."""
        if self.database_type == DatabaseType.POSTGRESQL:
            if not self.database_url or not self.database_url.startswith("postgresql"):
                if not all([self.postgres_user, self.postgres_password, self.postgres_db]):
                    raise ValueError(
                        "DATABASE_TYPE=postgresql requires either a postgresql DATABASE_URL or "
                        "POSTGRES_USER, POSTGRES_PASSWORD and POSTGRES_DB"
                    )
                # URL.create escapes special characters in the password
                self.database_url = URL.create(
                    "postgresql+asyncpg",
                    username=self.postgres_user,
                    password=self.postgres_password,
                    host=self.postgres_host,
                    port=self.postgres_port,
                    database=self.postgres_db,
                ).render_as_string(hide_password=False)
            elif self.database_url.startswith("postgresql://"):
                self.database_url = self.database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
        else:
            if not self.database_url or not self.database_url.startswith("sqlite"):
                self.database_url = DEFAULT_SQLITE_URL
            elif self.database_url.startswith("sqlite://"):
                self.database_url = self.database_url.replace("sqlite://", "sqlite+aiosqlite://", 1)
        return self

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
