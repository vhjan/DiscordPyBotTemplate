"""
Tests for the bot configuration.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/vhjan
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from bot.core.config import DEFAULT_SQLITE_URL, DatabaseType, LogLevel
from tests.conftest import make_config


def test_defaults_to_sqlite() -> None:
    config = make_config()
    assert config.database_type == DatabaseType.SQLITE
    assert config.database_url == DEFAULT_SQLITE_URL


def test_sqlite_url_uses_aiosqlite() -> None:
    assert make_config(database_url="sqlite:///data/other.db").database_url == "sqlite+aiosqlite:///data/other.db"


def test_postgres_url_is_built_from_parts() -> None:
    config = make_config(
        database_type="postgresql",
        postgres_user="bot",
        postgres_password="p@ss/word",
        postgres_db="discord",
        postgres_host="db",
    )
    # Special characters in the password must be escaped
    assert config.database_url == "postgresql+asyncpg://bot:p%40ss%2Fword@db:5432/discord"


def test_postgres_ignores_sqlite_url() -> None:
    config = make_config(
        database_type="postgresql",
        database_url=DEFAULT_SQLITE_URL,
        postgres_user="bot",
        postgres_password="pw",
        postgres_db="discord",
    )
    assert config.database_url.startswith("postgresql+asyncpg://")


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("postgres://u:p%40ss@host/db", "postgresql+asyncpg://u:p%40ss@host/db"),
        ("postgresql://u:p@host/db", "postgresql+asyncpg://u:p@host/db"),
        ("postgresql://u:p@host/db?sslmode=require", "postgresql+asyncpg://u:p@host/db?ssl=require"),
        (
            "postgresql://u:p@host/db?sslmode=require&channel_binding=require",
            "postgresql+asyncpg://u:p@host/db?ssl=require",
        ),
    ],
)
def test_postgres_url_is_normalized(url: str, expected: str) -> None:
    """Hosting providers hand out all of these."""
    assert make_config(database_type="postgresql", database_url=url).database_url == expected


@pytest.mark.parametrize(
    ("database_type", "url"),
    [("sqlite", "postgresql://u:hunter2@host/db"), ("postgresql", "mysql://u:hunter2@host/db"), ("sqlite", "hunter2")],
)
def test_wrong_database_url_fails(database_type: str, url: str) -> None:
    """Never fall back to another database silently, and don't print the password."""
    with pytest.raises(ValidationError, match="DATABASE_URL") as error:
        make_config(database_type=database_type, database_url=url)
    assert "hunter2" not in str(error.value)


@pytest.mark.parametrize(
    ("database_type", "url", "message"),
    [
        ("sqlite", "sqlite+pysqlite:///data/bot.db", r"sqlite\+aiosqlite"),
        ("postgresql", "postgresql+psycopg2://u:hunter2@host/db", r"postgresql\+asyncpg"),
        ("postgresql", "postgresql://u:hunter2@host/db?pgbouncer=true", "pgbouncer"),
    ],
)
def test_unsupported_database_url_fails(database_type: str, url: str, message: str) -> None:
    """Explain what's wrong, instead of crashing later when the bot connects to the database."""
    with pytest.raises(ValidationError, match=message) as error:
        make_config(database_type=database_type, database_url=url)
    assert "hunter2" not in str(error.value)


def test_secrets_are_not_printed() -> None:
    config = make_config(discord_token="secret", database_type="postgresql", database_url="postgresql://u:secret@h/d")
    assert "secret" not in repr(config)


def test_enums_ignore_case() -> None:
    config = make_config(log_level="debug", environment="Production")
    assert config.log_level == LogLevel.DEBUG
    assert config.is_production


def test_postgres_without_credentials_fails() -> None:
    with pytest.raises(ValidationError):
        make_config(database_type="postgresql")


def test_empty_values_use_defaults() -> None:
    config = make_config(ignored_cogs="", dev_guild_id="", discord_prefix="", owner_ids="")
    assert config.get_ignored_cogs_list() == []
    assert config.dev_guild_id is None
    assert config.discord_prefix == "!"
    assert config.owner_ids == set()


def test_ignored_cogs_list() -> None:
    assert make_config(ignored_cogs=" a, b ,,c").get_ignored_cogs_list() == ["a", "b", "c"]


def test_owner_ids_comma_separated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OWNER_IDS", "123, 456")
    assert make_config().owner_ids == {123, 456}


def test_invalid_timezone_fails() -> None:
    with pytest.raises(ValidationError):
        make_config(timezone="Mars/Olympus_Mons")


def test_privileged_intents_are_configurable() -> None:
    intents = make_config(intent_members=False, intent_message_content=False).get_intents()
    assert intents["members"] is False
    assert intents["message_content"] is False
