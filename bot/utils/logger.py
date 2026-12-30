"""
Logging configuration with colored console output and rotating log files.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import TYPE_CHECKING

import colorlog

if TYPE_CHECKING:
    from bot.core.config import BotConfig

DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# Handlers added by setup_logging, so calling it again replaces them instead of logging everything twice
_handlers: list[logging.Handler] = []


def _build_handlers(config: BotConfig) -> list[logging.Handler]:
    """
    Build the console (colored) and optional rotating file handlers.

    Args:
        config: Bot configuration

    Returns:
        List of configured handlers
    """
    # Console handler, only uses colors when the output is a terminal
    console_handler = colorlog.StreamHandler(sys.stdout)
    console_handler.setFormatter(
        colorlog.ColoredFormatter(
            "%(log_color)s%(asctime)s%(reset)s | "
            "%(log_color)s%(levelname)-8s%(reset)s | "
            "%(cyan)s%(name)s%(reset)s | "
            "%(message)s",
            datefmt=DATE_FORMAT,
            log_colors={
                "DEBUG": "blue",
                "INFO": "green",
                "WARNING": "yellow",
                "ERROR": "red",
                "CRITICAL": "red,bg_white",
            },
            stream=sys.stdout,
        )
    )
    handlers: list[logging.Handler] = [console_handler]

    # File handler with rotation
    if config.log_to_file:
        log_path = Path(config.log_file_path)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = RotatingFileHandler(
            filename=log_path,
            maxBytes=config.log_max_bytes,
            backupCount=config.log_backup_count,
            encoding="utf-8",
        )
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s", datefmt=DATE_FORMAT)
        )
        handlers.append(file_handler)

    return handlers


def setup_logging(config: BotConfig) -> logging.Logger:
    """
    Configure logging for the bot and all libraries.

    The handlers are added to the root logger, so everything ends up in the same console and log file: the bot,
    discord.py, SQLAlchemy, asyncio, and any `logging.getLogger(__name__)` in your own modules.

    Args:
        config: Bot configuration

    Returns:
        The logger of the bot, also available as `bot.logger`
    """
    root = logging.getLogger()
    for handler in _handlers:
        root.removeHandler(handler)
        handler.close()
    _handlers[:] = _build_handlers(config)
    for handler in _handlers:
        root.addHandler(handler)

    level = logging.getLevelNamesMapping()[config.log_level.value]
    # Libraries are noisy: only show their warnings and errors, unless in debug mode
    library_level = max(level, logging.INFO if config.debug_mode else logging.WARNING)
    root.setLevel(library_level)
    logging.getLogger("discord").setLevel(library_level)
    # INFO logs all SQL queries
    logging.getLogger("sqlalchemy.engine").setLevel(library_level)

    # "bot" is the parent of all `logging.getLogger(__name__)` loggers in this package
    logging.getLogger("bot").setLevel(level)
    logger = logging.getLogger(config.bot_name)
    logger.setLevel(level)
    return logger
