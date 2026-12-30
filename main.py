"""
Main entry point for the Discord bot.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/jvherck
"""

from __future__ import annotations

import sys

import discord
from pydantic import ValidationError

from bot import BotConfig, DiscordBot


def main() -> None:
    """Main function to start the bot."""
    # Load configuration
    try:
        config = BotConfig()
    except ValidationError as e:
        print(f"Invalid configuration in .env:\n{e}")
        sys.exit(1)

    if not config.discord_token:
        print("No Discord token found. Set DISCORD_TOKEN in your .env file (copy .env.example if you don't have one).")
        sys.exit(1)

    # Create and run bot
    bot = DiscordBot(config=config)

    try:
        bot.run()
    except discord.LoginFailure:
        print("Fatal error: invalid DISCORD_TOKEN. Check the token in your .env file.")
        sys.exit(1)
    except discord.PrivilegedIntentsRequired:
        print(
            "Fatal error: privileged intents are enabled in .env but not in the Discord Developer Portal.\n"
            "Enable them under Bot > Privileged Gateway Intents, or disable them in .env "
            "(INTENT_MEMBERS, INTENT_MESSAGE_CONTENT, INTENT_PRESENCES)."
        )
        sys.exit(1)
    except Exception as e:
        bot.logger.critical(f"Fatal error: {e}", exc_info=e)
        sys.exit(1)


if __name__ == "__main__":
    main()
