"""
Tests for the logging setup.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

from __future__ import annotations

import logging
from pathlib import Path

from bot.utils.logger import setup_logging
from tests.conftest import make_config


def test_everything_is_logged_once_to_the_same_file(tmp_path: Path) -> None:
    config = make_config(log_to_file=True, log_file_path=str(tmp_path / "logs" / "bot.log"))
    setup_logging(config)
    logger = setup_logging(config)  # Calling it again must not duplicate the output

    logger.info("from the bot")
    logging.getLogger("bot.cogs.example").info("from a module")
    logging.getLogger("discord").warning("from a library")
    logging.getLogger("discord").info("library noise")

    lines = (tmp_path / "logs" / "bot.log").read_text().splitlines()
    assert [line.rsplit(" | ", 1)[1] for line in lines] == ["from the bot", "from a module", "from a library"]

    setup_logging(make_config())  # Closes the log file
