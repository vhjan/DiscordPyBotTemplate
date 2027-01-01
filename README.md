# Discord.py Bot Template

A modern, production-ready Discord bot boilerplate built with Python 3.11+ and discord.py 2.7.1. Use this as your
starting point to build scalable, maintainable Discord bots with clean architecture and modern best practices.

## Features

✨ **Core Features**

- 🤖 Built with discord.py 2.7.1
- 🐍 Python 3.11+ support (tested up to 3.14)
- ⚙️ Type-safe configuration management with Pydantic
- 🎨 Beautiful colored console logging with file rotation (bot, discord.py and all other libraries)
- 📊 SQLAlchemy 2 with async support (SQLite & PostgreSQL)
- 🗃️ Database migrations with Alembic
- 🔄 Automatic cog/extension loading system
- 🛡️ Comprehensive error handling and logging (prefix and slash commands)
- 📝 Command usage tracking (prefix and slash commands), with automatic cleanup of old logs
- 🚦 Global per-user rate limiting
- 🎭 Customizable bot presence and status (including custom status and streaming)
- 🔧 Guild-specific configuration support, with a cached per-server prefix
- ⚡ uvloop event loop when available
- 🛑 Clean shutdown on Ctrl+C, `docker stop` and `/admin shutdown`

🚀 **Developer Experience**

- 📦 Easy setup with Docker and docker-compose
- 🔒 Environment-based configuration with .env
- 📋 Type hints throughout the codebase
- 🎯 **Slash commands first** (modern Discord UI), prefix and hybrid commands also supported
- 🔌 Hot-reloadable extensions
- 📊 Database health monitoring
- 📚 Template cogs for slash commands, events/tasks and UI components (Components v2, modals)
- 🚫 Ignore specific cogs (IGNORED_COGS)
- 📌 Simple versioning in `bot/__init__.py`
- ✅ Test suite (pytest) and GitHub Actions CI (Python 3.11 - 3.14, SQLite, PostgreSQL and Docker)
- 🔐 Locked dependencies, so every install gets the same versions
- 🧹 pre-commit hooks and Dependabot updates
- 🩺 Docker health check that detects a disconnected bot

## Project Structure

```
DiscordPyBotTemplate/
├── bot/
│   ├── cogs/
│   │   ├── __init__.py
│   │   ├── admin.py            # Admin slash commands (owner only)
│   │   ├── general.py          # General slash commands
│   │   ├── settings.py         # Per-server settings (prefix)
│   │   ├── template_events.py  # Template for event listeners and background tasks
│   │   ├── template_slash.py   # Template for slash commands
│   │   └── template_ui.py      # Template for buttons, layouts and modals
│   ├── core/
│   │   ├── __init__.py
│   │   ├── bot.py              # Main bot class
│   │   ├── config.py           # Configuration with Pydantic
│   │   └── tree.py             # App command tree (rate limiting, error handling)
│   ├── database/
│   │   ├── __init__.py
│   │   ├── manager.py          # Database operations
│   │   └── models.py           # SQLAlchemy models
│   ├── utils/
│   │   ├── __init__.py
│   │   └── logger.py           # Colored logging setup
│   └── __init__.py             # Package init + version management
├── data/                       # SQLite database (auto-created)
├── logs/                       # Log files (auto-created)
├── migrations/                 # Alembic database migrations
│   ├── versions/               # Migration scripts
│   └── env.py                  # Alembic environment (reads the database URL from .env)
├── scripts/                    # Scripts to run for easy setup/management (`python scripts/script.py`)
├── tests/                      # Tests (pytest)
├── .github/
│   ├── workflows/ci.yml        # GitHub Actions: lint, type check, tests and Docker build
│   └── dependabot.yml          # Monthly dependency updates
├── .env.example                # Example configuration
├── .gitignore
├── .pre-commit-config.yaml     # Linters that run before every commit
├── alembic.ini                 # Alembic configuration
├── docker-compose.yml
├── Dockerfile
├── LICENSE
├── main.py                     # Entry point
├── pyproject.toml              # Tool configuration (black, ruff, mypy)
├── README.md
├── requirements.in             # Bot dependencies (edit this one)
├── requirements.txt            # Lock file with the exact versions, generated from requirements.in
├── requirements-dev.in         # Development dependencies: tests, linters (edit this one)
└── requirements-dev.txt        # Lock file with the exact versions, generated from requirements-dev.in
```

## Getting Started

### Prerequisites

- Python 3.11 or higher
- A Discord bot token ([Create one here](https://discord.com/developers/applications))
- (Optional) PostgreSQL database
- (Optional) Docker and Docker Compose

### Installation

#### Option 1: Use as Template (Recommended)

1. **Click "Use this template" on GitHub** or clone the repository
   ```bash
   git clone https://github.com/vhjan/DiscordPyBotTemplate.git my-discord-bot
   cd my-discord-bot
   ```

2. **Create a virtual environment**
   ```bash
   python -m venv .venv

   # On Windows
   .venv\Scripts\activate

   # On Unix/MacOS
   source .venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt

   # Or, to also install the development tools (pytest, black, ruff, mypy)
   pip install -r requirements-dev.txt
   ```

4. **Configure environment variables**
   ```bash
   # Copy the example env file
   cp .env.example .env

   # Edit .env and add your Discord bot token
   # Minimum required: DISCORD_TOKEN
   ```

   The bot uses the privileged **Server Members** and **Message Content** intents by default. Enable them in the
   [Developer Portal](https://discord.com/developers/applications) under **Bot > Privileged Gateway Intents**, or
   disable them in `.env` with `INTENT_MEMBERS=false` / `INTENT_MESSAGE_CONTENT=false`.

5. **Invite the bot to your server**

   In the [Developer Portal](https://discord.com/developers/applications), open **OAuth2 > URL Generator**, select the
   scopes `bot` and `applications.commands` and the permissions your bot needs, and open the generated URL.

6. **Run the bot**
   ```bash
   python main.py
   ```

7. **Sync the slash commands**

   Discord only shows slash commands after you sync them. Send `!sync` in your server once (or `@YourBot sync`), and
   again whenever you add, remove or change the options of a slash command. Restart Discord if they don't show up.

#### Option 2: Docker Setup

1. **Clone the repository**
   ```bash
   git clone <your-repo-url>
   cd DiscordPyBotTemplate
   ```

2. **Configure environment variables**
   ```bash
   cp .env.example .env
   # Edit .env and add your configuration
   ```

3. **Build and run with Docker Compose**
   ```bash
   # Start with SQLite (default)
   docker compose up -d

   # Or start with PostgreSQL (set DATABASE_TYPE=postgresql in .env first)
   docker compose --profile postgres up -d
   ```

4. **View logs**
   ```bash
   docker compose logs -f bot
   ```

5. **Stop the bot**
   ```bash
   docker compose down
   ```

The SQLite database and log files are stored in Docker volumes (`bot_data` and `bot_logs`), which are kept when you
run `docker compose down`. **`docker compose down -v` deletes them.**

To back up the SQLite database, stop the bot first. SQLite writes recent changes to a separate file, so a copy made while
the bot is running can be incomplete or corrupt:

```bash
docker compose stop bot
docker compose cp bot:/app/data ./backups
docker compose start bot
```

### Upgrading from an Older Version

Only needed if you already ran a version of this template without the `migrations/` folder. Back up your database first.

1. **Stop the bot**, with Docker: `docker compose --profile postgres down`

2. **Docker with SQLite: copy your data to the new volumes.** The database and logs used to be stored in `./data` and
   `./logs`. They're now in Docker volumes that start out empty, so without this step the bot starts with a new database:

   ```bash
   docker compose build bot
   docker compose run --rm --user root -v "$PWD/data:/old/data:ro" -v "$PWD/logs:/old/logs:ro" bot \
     sh -c "cp -a /old/. /app/ && chown -R botuser:botuser /app/data /app/logs"
   ```

3. **Upgrade the database.** This converts the dates to timestamps with a timezone and adds the missing indexes:

   ```bash
   alembic stamp 7c1e5f0a94b3
   alembic -x old_prefix='!' upgrade head
   ```

   With Docker, put `docker compose run --rm bot` in front of both commands (or
   `docker compose --profile postgres run --rm bot` for PostgreSQL).

   Replace `!` with the `DISCORD_PREFIX` you used until now. Older versions saved it as the custom prefix of every server,
   which would keep those servers on the old prefix when you change `DISCORD_PREFIX`. `old_prefix` removes those copies.

4. **Start the bot again**

## Configuration

### Environment Variables

Configure your bot by editing the `.env` file. Here are the most important settings:

#### Required Settings

```env
DISCORD_TOKEN=your_bot_token_here
```

#### Bot Settings

```env
DISCORD_PREFIX=!                    # Default command prefix (servers can change it with /settings prefix)
OWNER_IDS=                         # Comma-separated owner user IDs (empty = application owner/team)
BOT_NAME=MyDiscordBot              # Bot name for logging
ENVIRONMENT=development            # development, staging, production
IGNORED_COGS=template_slash,template_events,template_ui  # Comma-separated cogs to ignore on startup
USE_UVLOOP=true                    # Use the faster uvloop event loop when installed (not on Windows)
```

#### Privileged Intents

```env
INTENT_MEMBERS=true                # Member events and cache
INTENT_MESSAGE_CONTENT=true        # Required for prefix commands
INTENT_PRESENCES=false             # Member statuses/activities
```

These must also be enabled in the Discord Developer Portal, otherwise the bot exits with an error on startup.

> **Note:** Version is managed in `bot/__init__.py` - no need to set it in `.env`

#### Database Settings

```env
# SQLite (default), stored in data/bot.db when DATABASE_URL is empty
DATABASE_TYPE=sqlite
DATABASE_URL=

# Run Alembic migrations on startup instead of only creating missing tables
DATABASE_MIGRATIONS=false

# Delete command and error logs older than this many days (0 = keep forever)
LOG_RETENTION_DAYS=90

# PostgreSQL (uncomment to use). The URL is built from these, unless DATABASE_URL is a postgresql URL
# DATABASE_TYPE=postgresql
# POSTGRES_USER=botuser
# POSTGRES_PASSWORD=secure_password
# POSTGRES_DB=discord_bot
# POSTGRES_HOST=postgres            # Use localhost when running the bot without Docker
# POSTGRES_PORT=5432
```

`postgres://` and `postgresql://` URLs from hosting providers work with `?sslmode=require`. `channel_binding` is ignored,
because asyncpg doesn't support it. The bot refuses to start when `DATABASE_URL` has other options asyncpg doesn't
support, uses another driver than `aiosqlite` or `asyncpg`, or doesn't match `DATABASE_TYPE`.

#### Logging Settings

```env
LOG_LEVEL=INFO                     # DEBUG, INFO, WARNING, ERROR, CRITICAL
LOG_TO_FILE=true
LOG_FILE_PATH=logs/bot.log
LOG_MAX_BYTES=10485760             # 10MB
LOG_BACKUP_COUNT=5
```

#### Feature Flags

```env
ENABLE_COMMAND_LOGGING=true        # Log command usage to database
ENABLE_ERROR_REPORTING=true        # Log errors to database
ENABLE_PRESENCE_UPDATE=true        # Update bot presence/status
```

#### Bot Presence

```env
PRESENCE_TYPE=playing              # playing, watching, listening, streaming, competing, custom
PRESENCE_TEXT=with commands | !help
PRESENCE_STATUS=online             # online, idle, dnd, invisible
PRESENCE_URL=                      # Twitch/YouTube URL, required for streaming
```

#### Rate Limiting

```env
MAX_COMMANDS_PER_MINUTE=20         # Per user, across all slash and prefix commands (0 = unlimited)
```

For per-command cooldowns, use `@app_commands.checks.cooldown(...)` (slash) or `@commands.cooldown(...)` (prefix).
See `/slow` in `template_slash.py`.

See `.env.example` for all available configuration options.

### `pyproject.toml` tool configuration

This file serves as the centralized configuration for code quality tools. It ensures that everyone using this template
has a consistent coding environment without needing to manually configure their editors.

**Note:** This file is used **strictly for tool configuration**. Project dependencies (libraries like `discord.py`) are
managed separately, see [Dependencies](#dependencies).

The following tools are pre-configured:

- **Black (Formatter):**
    - Configured with a **line length of 120** (instead of the default 88) to accommodate modern screens and slightly
      longer discord.py lines.
    - Targets Python 3.11+ syntax.

> **JetBrains Integration:** If you use PyCharm, you can configure the IDE to use the Black binary (and this
> configuration file) automatically when you run the standard "Reformat Code" action.
> 1. Go to **Settings/Preferences** > **Tools** > **Black**.
> 2. Check the box **"On code reformat"**.
> 3. Now, pressing `Ctrl+Alt+L` (or your specific reformat shortcut) will format the file using Black settings
     defined here.
>
> ![use-black-formatter-setting.png](resources/images/use-black-formatter-setting.png)

- **Ruff (Linter):**
    - A high-performance replacement for Flake8 and Isort.
    - Sorts imports automatically and catches common bugs or style issues.
    - Configured to ignore minor stylistic nitpicks so you can focus on logic.


- **Mypy (Type Checker):**
    - **Beginner-Friendly Mode:** Strictness settings are set to `false`. Mypy will help you catch logical errors (like
      adding a string to a number) but will **not** force you to write type hints for every single function.
    - Includes `ignore_missing_imports` to prevent false positives from libraries that don't fully support typing.

> Check the [Code Formatting](#code-formatting) section to see examples of how to use these tools.

---

## Usage

This is a **boilerplate** - you're meant to clone/fork it and build your bot directly on top of it. This is your
starting codebase, not a library to install.

### Building Your Bot

1. **Modify the bot configuration** in `.env` to match your needs
2. **Add your own cogs** to the `bot/cogs/` directory
3. **Customize the bot behavior** by editing `bot/core/bot.py`
4. **Add your own database models** in `bot/database/models.py`
5. **Update bot metadata** in `bot/__init__.py` (version, author)

### Extending the Bot Class

You can subclass `DiscordBot` in `main.py` for custom initialization:

```python
from bot import DiscordBot, BotConfig


class MyBot(DiscordBot):
    """Your custom bot."""

    async def on_ready(self):
        await super().on_ready()
        self.logger.info("My custom bot is ready!")
        # Add your custom startup logic here


if __name__ == "__main__":
    bot = MyBot()
    bot.run()
```

### Startup Methods

The `DiscordBot` class provides three methods to start your bot:

1. **`run()` (Recommended)**
    - **Description:** The standard, most robust way to start the bot. It handles the event loop, signals (Ctrl+C and
      SIGTERM), and cleanup automatically.
    - **Usage:** `bot.run()`
    - **When to use:** For almost all standard use cases where the bot is the main application.

2. **`run_with_asyncio()`**
    - **Description:** Same as `run()`, but always with the default asyncio event loop instead of uvloop.
    - **Usage:** `bot.run_with_asyncio()`
    - **When to use:** If a library doesn't work with uvloop. You can also set `USE_UVLOOP=false`.

3. **`start()`**
    - **Description:** An `async` method that starts the bot connection. It **does not** handle the event loop; you must
      await it inside an existing loop, and close the bot yourself.
    - **Usage:** `async with bot: await bot.start()`
    - **When to use:** If you are integrating the bot into a larger async application (e.g., running alongside a web
      server like FastAPI or Aiohttp) and already have an event loop running.

### Creating Cogs

Create new cogs in the `bot/cogs/` directory. They will be automatically loaded on startup.

#### Template Cogs

The template includes three example cogs (ignored by default in `.env`):

1. **`template_slash.py`** - Shows how to create slash commands
    - Simple slash commands
    - Commands with parameters, choices, `Range` and autocomplete
    - Command groups (subcommands)
    - Per-command cooldowns
    - Context menus (right-click a user or message > Apps)
    - User-installable commands that work in DMs and any server (`/hello`)
    - Timestamp options, new in discord.py 2.7 (`/timestamp`)
    - Hybrid commands that work as both `/echo` and `!echo`
    - Embed creation

2. **`template_events.py`** - Shows how to handle Discord events and run background tasks
    - Message events (`on_message`, `on_message_edit`, `on_message_delete`)
    - Member events (`on_member_join`, `on_member_remove`)
    - Reaction events (`on_reaction_add`, `on_raw_reaction_add`)
    - Voice state events (`on_voice_state_update`)
    - Background tasks with `discord.ext.tasks` (every N minutes, and daily at a fixed time)

3. **`template_ui.py`** - Shows how to use UI components (`/ui ...`)
    - `/ui buttons` - Buttons and a select menu, restricted to the user who ran the command, disabled on timeout
    - `/ui persistent` - A button that keeps working after the bot restarts (`DynamicItem`)
    - `/ui layout` - A Components v2 layout (`LayoutView` with `Container`, `Section`, `Thumbnail`, `MediaGallery`)
    - `/ui form` - A modal with text inputs, a radio group, a checkbox group and a checkbox (discord.py 2.7)

To use these templates:

1. Copy the template file and rename it
2. Modify the code to fit your needs
3. Remove it from `IGNORED_COGS` in `.env` (or remove the `IGNORED_COGS` line entirely)

#### Slash Command Example

```python
import discord
from discord import app_commands
from discord.ext import commands
from bot.core.bot import DiscordBot


class MyCog(commands.Cog):
    """My custom cog."""

    def __init__(self, bot: DiscordBot):
        self.bot = bot

    @app_commands.command(name="mycommand", description="My custom command")
    @app_commands.describe(text="Some text parameter")
    async def my_command(self, interaction: discord.Interaction, text: str):
        """My custom slash command."""
        await interaction.response.send_message(f"You said: {text}")


async def setup(bot: DiscordBot):
    """Required setup function."""
    await bot.add_cog(MyCog(bot))
```

#### Event Listener Example

```python
import discord
from discord.ext import commands
from bot.core.bot import DiscordBot


class MyEventCog(commands.Cog):
    """Handle Discord events."""

    def __init__(self, bot: DiscordBot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """Listen for messages."""
        if message.author.bot:
            return
        # Handle message event
        pass


async def setup(bot: DiscordBot):
    """Required setup function."""
    await bot.add_cog(MyEventCog(bot))
```

#### Logging and Errors

Use `self.bot.logger` in cogs, or the standard `logging.getLogger(__name__)` in any other module of the `bot` package.
Both follow `LOG_LEVEL` and write to the same console and log file.

You don't need a `try`/`except` around every command. Unexpected errors in commands and event listeners are logged,
saved to the `error_log` table, and the user gets a friendly reply. To handle an error yourself, add a handler to the
command (`@my_command.error`) or cog (`cog_app_command_error`): the global handler won't reply anymore.

#### Ignoring Cogs

To temporarily disable a cog without deleting it, add it to `IGNORED_COGS` in your `.env` file:

```env
IGNORED_COGS=template_slash,template_events,work_in_progress_cog
```

This is useful for:

- Keeping template cogs in your project for reference
- Disabling work-in-progress features
- Testing without certain cogs loaded

### Database Usage

The bot includes a powerful database manager that works with both SQLite and PostgreSQL.

#### Using Existing Models

```python
from bot.database.models import GuildConfig, UserData

# Get guild configuration
guild_config = await bot.db.get(GuildConfig, guild_id)

# Create user data
user = UserData(
    user_id=123456789,
    username="TestUser",
    experience=100,
    level=5
)
await bot.db.create(user)

# Update user data
user.experience += 50
await bot.db.update(user)  # Only writes what you changed, and inserts the record if it doesn't exist yet

# Multiple operations in one transaction (rolled back if an exception is raised)
async with bot.db.session() as session:
    session.add(UserData(user_id=1, username="a"))
    session.add(UserData(user_id=2, username="b"))

# Raw SQL (always pass values as parameters)
rows = await bot.db.execute_raw("SELECT * FROM user_data WHERE level > :level", {"level": 5})
```

#### Creating Custom Models

Add your models to `bot/database/models.py` (or import them there, so Alembic can find them):

```python
from datetime import datetime
from sqlalchemy import BigInteger, String
from sqlalchemy.orm import Mapped, mapped_column
from bot.database.models import Base, UTCDateTime, utcnow


class MyModel(Base):
    """Custom database model."""

    __tablename__ = "my_table"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger)
    data: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
```

Use `UTCDateTime` for dates: it always returns timezone-aware datetimes, which SQLite doesn't do by itself.

#### Database Migrations (Alembic)

By default, the bot creates missing tables on startup (`create_all`). That's convenient while developing, but it never
changes tables that already exist: if you add a column to a model, existing databases won't get it.

[Alembic](https://alembic.sqlalchemy.org/) solves this with versioned migration scripts in `migrations/versions/`:

```bash
# 1. Change your models, then generate a migration (compares your models with the database)
alembic revision --autogenerate -m "add level column"

# 2. Check the generated file in migrations/versions/, then apply it
alembic upgrade head

# Undo the last migration
alembic downgrade -1
```

Alembic reads the database URL from your `.env`, just like the bot. Set `DATABASE_MIGRATIONS=true` to let the bot
run `alembic upgrade head` automatically on startup instead of `create_all` (recommended in production).

> **Existing database?** If this version of the bot created your tables with `create_all`, mark the database as up to
> date once with `alembic stamp head`, then use migrations from then on. If an older version created them, follow
> [Upgrading from an Older Version](#upgrading-from-an-older-version) instead, because those tables are different.

### Built-in Commands

#### Admin Commands (Owner Only)

Admin commands are grouped under `/admin` and are only visible to server administrators (only the bot owner can
use them). Some have prefix-based fallbacks (using `!`) for troubleshooting:

- `/admin sync` (or `!sync [global|current|copy|clear]`) - Sync slash commands
- `/admin reload <extension>` - Reload a cog (with autocomplete)
- `/admin load <extension>` - Load a cog
- `/admin unload <extension>` - Unload a cog
- `/admin cogs` - List all loaded cogs
- `/admin shutdown` - Shut down the bot (Docker Compose starts it again, use `docker compose stop` to keep it off)
- `/admin dbhealth` (or `!dbhealth`) - Check database health

#### Settings Commands (Manage Server permission)

- `/settings prefix [prefix]` - Show or change the prefix for text commands in this server. It replaces the default
  prefix, mentioning the bot (`@YourBot help`) always works
- `/settings reset-prefix` - Reset the prefix to `DISCORD_PREFIX`

#### General Commands (All Users)

Built-in slash commands available to all users:

- `/ping` - Check bot latency
- `/info` - Display bot information
- `/serverinfo` - Display server information (guild only)

## Development

### Dependencies

The dependencies are listed in `requirements.in` and `requirements-dev.in`. The exact versions of everything that gets
installed are locked in `requirements.txt` and `requirements-dev.txt`, so your computer, CI and Docker all use the same.

To add, remove or change a dependency, edit the `.in` file and update the lock files with
[uv](https://docs.astral.sh/uv/) (`pip install uv`):

```bash
uv pip compile --universal --python-version 3.11 requirements.in -o requirements.txt
uv pip compile --universal --python-version 3.11 requirements-dev.in -o requirements-dev.txt
```

Versions that are already locked stay the same. Add `--upgrade` to both commands to update everything, or
`--upgrade-package discord.py` for a single package. Then install the result with
`pip install -r requirements-dev.txt`.

### Code Formatting

```bash
# Format with black
black .

# Lint with ruff
ruff check .

# Type checking with mypy
mypy bot main.py tests
```

To run black and ruff automatically before every commit:

```bash
pre-commit install
```

### Testing

```bash
pip install -r requirements-dev.txt
pytest
```

The tests run without connecting to Discord: they check the configuration, the database manager, the migrations, startup
and shutdown, and that all cogs load and produce valid slash command definitions. `tests/test_commands.py` shows how to
test your own slash commands with a fake interaction.

The database tests also run on PostgreSQL when you set `TEST_POSTGRES_URL`. Use an empty database, because **the tests
delete the bot's tables**:

```bash
docker run --rm -d --name bot-test-db -e POSTGRES_PASSWORD=test -p 127.0.0.1:5433:5432 postgres:17-alpine
TEST_POSTGRES_URL=postgresql://postgres:test@localhost:5433/postgres pytest
docker stop bot-test-db
```

GitHub Actions (`.github/workflows/ci.yml`) runs all of this on every pull request and push to `main`, together with
black, ruff, mypy and a build of the Docker image.

### Hot Reloading

While the bot is running, you can reload cogs without restarting using the `/admin reload` slash command in Discord:

```
/admin reload general  # Reloads the general cog
```

## Docker Deployment

### Building the Image

```bash
docker build -t discord-bot:latest .
```

### Using Docker Compose

```bash
# Start the bot (SQLite)
docker compose up -d

# Start the bot with PostgreSQL
docker compose --profile postgres up -d

# View logs
docker compose logs -f bot

# Restart bot
docker compose restart bot

# Stop all services
docker compose down

# Rebuild and restart
docker compose up -d --build
```

### Production Tips

1. Use PostgreSQL instead of SQLite for better performance
2. Set `ENVIRONMENT=production` in your `.env` file
3. Set `DATABASE_MIGRATIONS=true` and use Alembic migrations for schema changes
4. Use strong passwords for database credentials
5. Set `LOG_RETENTION_DAYS` so the command and error logs don't grow forever (log files are rotated automatically)
6. Use Docker secrets for sensitive data
7. Back up your database regularly (see [how to back up SQLite](#option-2-docker-setup))
8. Check `docker ps`: the container is marked `unhealthy` when the bot loses its connection to Discord

## Troubleshooting

### Common Issues

**Bot not starting:**

- Check that `DISCORD_TOKEN` is set correctly in `.env`
- "Privileged intents" error: enable the intents in the Developer Portal, or disable them in `.env`
- Verify Python version is 3.11 or higher
- Check logs in the `logs/` directory

**Database errors:**

- Ensure the `data/` directory is writable (it's created automatically)
- For PostgreSQL, verify connection details and that the database is running
- Check database health with `!dbhealth` command

**Commands not responding:**

- Verify bot has `MESSAGE_CONTENT` intent enabled in Discord Developer Portal
- Check bot has necessary permissions in the server
- Review command prefix in configuration

**Slash commands not appearing:**

- Run `!sync` to sync commands globally
- Use `!sync copy` for an instant sync to the current guild (for testing), and `!sync clear` to remove them again
- Or set `DEBUG_MODE=true` and `DEV_GUILD_ID` to sync to your test server on every startup
- Verify bot has `applications.commands` scope

### Debug Mode

Enable debug mode for verbose logging:

```env
DEBUG_MODE=true
LOG_LEVEL=DEBUG
```

## Contributing

Feel free to submit issues and pull requests to improve this template!

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Support

- **Documentation:** [discord.py docs](https://discordpy.readthedocs.io/)
- **Discord.py Server:** [discord.gg/dpy](https://discord.gg/dpy)
- **Issues:** [GitHub Issues](https://github.com/vhjan/DiscordPyBotTemplate/issues)

## Credits

Created by [Jan Van Herck](https://github.com/vhjan)

Built with:

- [discord.py](https://github.com/Rapptz/discord.py) - Discord API wrapper
- [SQLAlchemy](https://www.sqlalchemy.org/) - Database ORM
- [Pydantic](https://docs.pydantic.dev/) - Configuration management
- [colorlog](https://github.com/borntyping/python-colorlog) - Colored logging
