# Discord.py Bot Template

A starting point for Discord bots, built with Python 3.11+ and discord.py 2.7+. It comes with configuration, logging,
error handling, a database, tests and Docker already set up, so you can start with the commands of your bot.

This is a template, not a library: you create your own repository from it and change whatever you want.

## Features

**Bot**

- 🎯 Slash commands, prefix commands, hybrid commands, context menus and UI components
- 🔄 Cogs are loaded automatically, and can be reloaded while the bot is running
- 🛡️ Errors in commands and event listeners are logged, saved to the database, and answered with a friendly message
- 📝 Command usage log, with automatic cleanup of old logs
- 🚦 Rate limit per user across all commands
- 🔧 Prefix per server
- 🎭 Configurable presence and status
- 🛑 Clean shutdown on Ctrl+C, `docker stop` and `/admin shutdown`

**Infrastructure**

- ⚙️ Validated configuration from `.env` with Pydantic
- 📊 SQLAlchemy 2 (async) with SQLite or PostgreSQL, and Alembic for database migrations
- 🎨 Colored console logging and rotating log files
- 🩺 Docker image with a health check that detects a disconnected bot
- ⚡ uvloop event loop when available

**Development**

- 📚 Example cogs for slash commands, events, background tasks, buttons, layouts and modals
- ✅ Tests with pytest, and GitHub Actions for Python 3.11 - 3.14, SQLite, PostgreSQL and Docker
- 🧹 black, ruff, mypy and pre-commit are configured
- 🔐 Locked dependencies, with monthly updates from Dependabot

## Getting Started

You need [Python 3.11 or higher](https://www.python.org/downloads/) and a Discord account. Docker and PostgreSQL are
optional, you don't need them to develop your bot.

### 1. Create Your Own Repository

Click **Use this template > Create a new repository** at the top of the GitHub page, and clone the repository you
created:

```bash
git clone https://github.com/<your-username>/<your-bot>.git
cd <your-bot>
```

Or do both at once with the [GitHub CLI](https://cli.github.com/):

```bash
gh repo create my-discord-bot --template vhjan/DiscordPyBotTemplate --private --clone
cd my-discord-bot
```

Not using GitHub? Download the template with **Code > Download ZIP**, and run `git init` in the extracted folder.

### 2. Create a Discord Application

In the [Discord Developer Portal](https://discord.com/developers/applications):

1. Click **New Application**
2. Under **Bot**, click **Reset Token** and copy the token. Anyone who has it can control your bot, so keep it secret
3. Under **Bot > Privileged Gateway Intents**, enable **Server Members Intent** and **Message Content Intent**
   (or turn them off in `.env`, see [Privileged Intents](#privileged-intents))
4. Under **OAuth2 > URL Generator**, select the scopes `bot` and `applications.commands` and the permissions your bot
   needs. Open the generated URL to invite the bot to your server

### 3. Install and Configure

```bash
# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate     # Windows: .venv\Scripts\activate

# Install the bot and the development tools (tests, linters)
pip install -r requirements-dev.txt

# Create .env from .env.example
python scripts/setup.py
```

Open `.env` and set `DISCORD_TOKEN` to the token you copied. The other settings have working defaults.

### 4. Run the Bot

```bash
python main.py
```

Discord only shows slash commands after you sync them. Send `!sync` in your server once, and again whenever you add or
remove a slash command, or change its name, description or options. Then try `/ping`. If the commands don't show up,
restart Discord.

### 5. Make It Yours

- [ ] Set `BOT_NAME` in `.env`, and the version and author in `bot/__init__.py`
- [ ] Change `name` and both `container_name`s in `docker-compose.yml`, if you're going to use Docker. Do this before the
      first start, because the name of the data volumes depends on it
- [ ] Replace this README with one about your bot
- [ ] Keep the copyright notice in `LICENSE`, and add your own license if you publish your bot
- [ ] Delete the example cogs (`bot/cogs/template_*.py`) when you no longer need them

## Project Structure

```
├── bot/
│   ├── cogs/                   # Your commands and event listeners go here
│   │   ├── admin.py            # Commands for the bot owner
│   │   ├── general.py          # /ping, /info and /serverinfo
│   │   ├── settings.py         # Settings per server (prefix)
│   │   └── template_*.py       # Examples, not loaded by default
│   ├── core/
│   │   ├── bot.py              # Main bot class
│   │   ├── config.py           # Settings from .env
│   │   └── tree.py             # Rate limiting and error handling for slash commands
│   ├── database/
│   │   ├── manager.py          # Database operations
│   │   └── models.py           # Database tables
│   ├── utils/
│   │   └── logger.py           # Logging setup
│   └── __init__.py             # Version and author
├── migrations/                 # Alembic database migrations
├── scripts/setup.py            # Creates .env and checks your installation
├── tests/
├── .github/                    # CI and Dependabot
├── main.py                     # Entry point
├── .env.example                # All settings, with explanations
├── requirements.in             # Dependencies of the bot (edit this one)
├── requirements.txt            # Lock file, generated from requirements.in
├── requirements-dev.in         # Development tools (edit this one)
├── requirements-dev.txt        # Lock file, generated from requirements-dev.in
├── pyproject.toml              # Settings of black, ruff, mypy and pytest
├── alembic.ini                 # Settings of Alembic
├── Dockerfile
└── docker-compose.yml
```

The bot creates `data/` (SQLite database) and `logs/` when it needs them. Git ignores both, and `.env`.

## Building Your Bot

### Cogs

A cog is a class with related commands and event listeners. Every file in `bot/cogs/` is loaded on startup, so adding a
command starts with a new file, for example `bot/cogs/fun.py`:

```python
from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

if TYPE_CHECKING:
    from bot.core.bot import DiscordBot


class Fun(commands.Cog):
    """Commands just for fun."""

    def __init__(self, bot: DiscordBot):
        self.bot = bot

    @app_commands.command(name="say", description="Repeat a message")
    @app_commands.describe(text="The text to repeat")
    async def say(self, interaction: discord.Interaction, text: str) -> None:
        await interaction.response.send_message(text)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        self.bot.logger.info(f"{member} joined {member.guild.name}")


async def setup(bot: DiscordBot) -> None:
    """Called by discord.py when the cog is loaded."""
    await bot.add_cog(Fun(bot))
```

Restart the bot (or use `/admin load fun`) and send `!sync`.

#### Example Cogs

- **`template_slash.py`**: options, choices, autocomplete, subcommands, cooldowns, context menus, user-installable
  commands, timestamps, hybrid commands and embeds
- **`template_events.py`**: message, member, reaction and voice events, and background tasks (every 30 minutes and daily)
- **`template_ui.py`**: buttons and selects, buttons that keep working after a restart, Components v2 layouts and modals

To use one as the start of your own cog, copy it to a new file in `bot/cogs/` and change the class and command names.
The copy is loaded automatically.

To try an example without changing it, remove it from `IGNORED_COGS` in `.env` and restart the bot. `IGNORED_COGS` works
for your own cogs too, for example when one isn't finished yet. An empty `IGNORED_COGS` loads everything, including the
examples.

#### Reloading

After changing a cog, `/admin reload <name>` loads the new code without restarting the bot. Changes outside `bot/cogs/`
need a restart.

### Errors and Logging

You don't need a `try`/`except` around every command. Unexpected errors in commands and event listeners are logged and
saved to the `error_log` table, and the user gets a friendly reply to a failed command.

To handle errors yourself, add a handler to the command (`@my_command.error`) or cog (`cog_app_command_error`, or
`cog_command_error` for prefix commands). The bot won't send its own reply then.

Use `self.bot.logger` in cogs, or the standard `logging.getLogger(__name__)` in any other module of the `bot` package.
Both follow `LOG_LEVEL` and write to the console and the log file.

### Built-in Commands

| Command                                  | Who can use it           | Description                                             |
|------------------------------------------|--------------------------|---------------------------------------------------------|
| `/ping`                                  | Everyone                 | Show the latency                                        |
| `/info`                                  | Everyone                 | Show information about the bot                          |
| `/serverinfo`                            | Everyone                 | Show information about the server                       |
| `/settings prefix [prefix]`              | Manage Server permission | Show or change the prefix in this server                |
| `/settings reset-prefix`                 | Manage Server permission | Go back to `DISCORD_PREFIX`                             |
| `/admin sync`, `!sync`                   | Bot owner                | Sync the slash commands                                 |
| `/admin load`, `reload`, `unload <name>` | Bot owner                | Manage cogs while the bot is running                    |
| `/admin cogs`                            | Bot owner                | List the loaded cogs                                    |
| `/admin dbhealth`, `!dbhealth`           | Bot owner                | Check the database connection                           |
| `/admin shutdown`                        | Bot owner                | Stop the bot (Docker Compose will start it again)       |

The bot owner is the owner or team of the application in the Developer Portal, or the users in `OWNER_IDS`. Server
administrators can see the `/admin` commands, but not use them.

A server prefix replaces the default one. Mentioning the bot (`@YourBot sync`) always works, even without the Message
Content intent.

`!sync` and `/admin sync` have four options:

- `global` (default): sync to all servers
- `copy`: copy all commands to the current server, useful for testing
- `clear`: remove the commands that were added with `copy`
- `current`: sync only the commands that were made for the current server

### Database

The bot uses SQLite by default, without any setup. Use the database through `self.bot.db` in a cog:

```python
from bot.database.models import UserData

# Create
user = await self.bot.db.create(UserData(user_id=123456789, username="Test", level=5))

# Read, by primary key or another unique column (None if it doesn't exist)
user = await self.bot.db.get(UserData, 123456789)
users = await self.bot.db.get_all(UserData, limit=10)

# Update: only writes what you changed, and inserts the record if it doesn't exist yet
user.experience += 50
await self.bot.db.update(user)

# Delete
await self.bot.db.delete(user)

# Multiple operations in one transaction (rolled back if an exception is raised)
async with self.bot.db.session() as session:
    session.add(UserData(user_id=1, username="a"))
    session.add(UserData(user_id=2, username="b"))

# Raw SQL (always pass values as parameters)
rows = await self.bot.db.execute_raw("SELECT * FROM user_data WHERE level > :level", {"level": 5})
```

#### Models

The bot itself uses `CommandLog`, `ErrorLog` and the prefix in `GuildConfig`. `UserData` and the other columns of
`GuildConfig` are examples. Add your own models to `bot/database/models.py`:

```python
class MemberWarning(Base):
    """A warning given to a member."""

    __tablename__ = "warnings"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger)  # Discord IDs don't fit in a normal integer
    reason: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
```

Use `UTCDateTime` for dates: it always returns timezone-aware datetimes, which SQLite doesn't do by itself.

#### Migrations

By default, the bot creates missing tables on startup. It never changes tables that already exist: if you add a column
to a model, your existing database won't get it. While you're still experimenting, you can delete `data/bot.db` and
start over. Once you have data to keep, use [Alembic](https://alembic.sqlalchemy.org/) migrations instead:

1. Set `DATABASE_MIGRATIONS=true` in `.env`. The bot now runs the migrations in `migrations/versions/` on startup.

2. If you already started the bot before, its tables were created without Alembic. Tell Alembic that they match the
   existing migrations. Do this once, **before** you change your models:
   ```bash
   alembic stamp head
   ```

3. Whenever you change your models, generate a migration, check the generated file and commit it:
   ```bash
   alembic revision --autogenerate -m "add warnings table"
   ```

4. Restart the bot to apply it, or run `alembic upgrade head`. `alembic downgrade -1` undoes the last migration.

Did you already add or change models before switching to migrations? If you don't need your data, delete `data/bot.db`,
run `alembic upgrade head` and continue with step 3.

### Changing the Bot Class

For changes to the bot itself, edit `bot/core/bot.py`. You can also make a subclass, and use it in `main.py` instead of
`DiscordBot`:

```python
from bot import DiscordBot


class MyBot(DiscordBot):
    async def setup_hook(self) -> None:
        """Runs once, before the bot connects to Discord (on_ready can run multiple times)."""
        await super().setup_hook()
        self.logger.info("Put your own startup code here")
```

`main.py` starts the bot with `bot.run()`, which handles the event loop, Ctrl+C and SIGTERM. There are two alternatives:

- `bot.run_with_asyncio()` does the same without uvloop, in case a library doesn't work with it. Setting
  `USE_UVLOOP=false` has the same effect.
- `bot.start()` runs the bot inside an event loop you already have, for example next to a web server:
  `async with bot: await bot.start()`

## Configuration

The bot reads its settings from `.env` and validates them on startup. [`.env.example`](.env.example) lists all settings
with an explanation. To add your own, add a field to `BotConfig` in `bot/core/config.py`: `my_setting: int = 5` is set
with `MY_SETTING` and available as `self.bot.config.my_setting`.

### Privileged Intents

Discord requires you to enable these in the Developer Portal, otherwise the bot exits with an error on startup:

| Setting                  | Default | Needed for                                                |
|--------------------------|---------|-----------------------------------------------------------|
| `INTENT_MEMBERS`         | `true`  | Member join and leave events, and the list of members     |
| `INTENT_MESSAGE_CONTENT` | `true`  | Prefix commands, and reading messages in event listeners  |
| `INTENT_PRESENCES`       | `false` | Status and activities of members                          |

Turn off the ones you don't need. Discord has to approve them for bots in 100 or more servers.

### PostgreSQL

Set `DATABASE_TYPE=postgresql`, and either the `POSTGRES_*` settings or a `DATABASE_URL`. Without Docker, also change
`POSTGRES_HOST` to `localhost` or the address of your server.

`postgres://` and `postgresql://` URLs from hosting providers work, including `?sslmode=require`. `channel_binding` is
ignored, because asyncpg doesn't support it. The bot refuses to start if the URL has other options that asyncpg doesn't
support, or doesn't match `DATABASE_TYPE`.

### Rate Limiting

`MAX_COMMANDS_PER_MINUTE` limits how many commands a user can run per minute, over all commands together. For a limit on
one command, use `@app_commands.checks.cooldown(...)` (slash) or `@commands.cooldown(...)` (prefix). See `/slow` in
`template_slash.py`.

## Development

### Tests

```bash
pytest
```

The tests don't connect to Discord or use the database in your `.env`. They check the configuration, the database, the
migrations, startup and shutdown, and that all cogs load with valid slash commands. That includes the cogs you add.
`tests/test_commands.py` shows how to test a slash command with a fake interaction.

The database tests use SQLite, and also PostgreSQL when you set `TEST_POSTGRES_URL`. Use an empty database, because
**the tests delete the bot's tables**:

```bash
docker run --rm -d --name bot-test-db -e POSTGRES_PASSWORD=test -p 127.0.0.1:5433:5432 postgres:17-alpine
TEST_POSTGRES_URL=postgresql://postgres:test@localhost:5433/postgres pytest
docker stop bot-test-db
```

### Code Quality

```bash
black .                      # Format the code
ruff check .                 # Find mistakes and sort imports (add --fix to fix them)
mypy bot main.py tests       # Check the types
```

To run black and ruff automatically before every commit, run `pre-commit install` once.

The settings are in `pyproject.toml`. Lines can be 120 characters long, and mypy isn't strict: it checks the type hints
you write, but doesn't require them everywhere.

<details>
<summary>Format automatically in PyCharm</summary>

Go to **Settings > Tools > Black** and check **On code reformat**. The "Reformat Code" action now uses black with the
settings of this project.

![Black settings in PyCharm](resources/images/use-black-formatter-setting.png)

</details>

### Dependencies

`requirements.in` and `requirements-dev.in` list the dependencies. `requirements.txt` and `requirements-dev.txt` are
lock files with the exact versions of everything that gets installed, so your computer, CI and Docker all use the same.

To add, remove or change a dependency, edit the `.in` file and update the lock files with
[uv](https://docs.astral.sh/uv/) (`pip install uv`):

```bash
uv pip compile --universal --python-version 3.11 requirements.in -o requirements.txt
uv pip compile --universal --python-version 3.11 requirements-dev.in -o requirements-dev.txt
pip install -r requirements-dev.txt
```

Versions that are already locked stay the same. Add `--upgrade` to both `uv` commands to update everything, or
`--upgrade-package aiohttp` for one package. discord.py has a fixed version in `requirements.in`, because new versions
can change how your bot works. Change it there to update it.

### GitHub Actions

`.github/workflows/ci.yml` runs the tests and the tools above on every pull request and push to `main`. It also checks
the lock files and builds the Docker image. Dependabot opens pull requests for outdated dependencies every month.

## Deployment

Your bot has to run somewhere all the time, for example on a small server (VPS). Docker Compose is the easiest way: it
installs everything, and restarts the bot after a crash or reboot.

On a server with [Docker](https://docs.docker.com/engine/install/), clone your repository, create a `.env` file and
start the bot:

```bash
git clone https://github.com/<your-username>/<your-bot>.git
cd <your-bot>
cp .env.example .env         # Set at least DISCORD_TOKEN
docker compose up -d
```

Use a separate Discord application for development. If your bot runs twice with the same token, both copies respond to
every command.

| Command                                     | Description                                  |
|---------------------------------------------|----------------------------------------------|
| `docker compose logs -f bot`                | Follow the logs                              |
| `docker compose ps`                         | Show whether the bot is running and healthy  |
| `git pull && docker compose up -d --build`  | Update to the latest version of your code    |
| `docker compose stop`                       | Stop the bot until you start it again        |
| `docker compose down`                       | Stop the bot and remove the containers       |

Run `!sync` after an update that changes slash commands.

### PostgreSQL with Docker

SQLite is fine for most bots. To use PostgreSQL instead, change these settings in `.env` before you start the bot.
Compose then starts a PostgreSQL container too:

```env
DATABASE_TYPE=postgresql
POSTGRES_PASSWORD=<a strong password>
COMPOSE_PROFILES=postgres
```

PostgreSQL only uses the password when it creates the database, so changing it in `.env` later isn't enough.

### Data and Backups

The database and log files are stored in Docker volumes, which are kept when you update the bot or run
`docker compose down`. **`docker compose down -v` deletes them.**

To back up SQLite, stop the bot first. SQLite writes recent changes to a separate file, so a copy made while the bot is
running can be incomplete or corrupt:

```bash
docker compose stop bot
docker compose cp bot:/app/data ./backups
docker compose start bot
```

To back up PostgreSQL:

```bash
docker compose exec postgres sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > backup.sql
```

### Checklist

- [ ] The token and passwords are only in `.env` on the server, not in your repository
- [ ] `DATABASE_MIGRATIONS=true`, so changes to your models are applied when you update the bot. Did you start the bot
      without it before? Then run `docker compose run --rm bot alembic stamp head` once, see [Migrations](#migrations)
- [ ] `LOG_RETENTION_DAYS` is set, so the logs in the database don't keep growing (90 days in `.env.example`)
- [ ] You make regular backups, and store them somewhere else

## Troubleshooting

**The bot doesn't start**

- The error message tells you which setting is wrong. Also check the log file in `logs/`, or `docker compose logs bot`
- "Privileged intents" error: enable the intents in the Developer Portal, or turn them off in `.env`
- PostgreSQL: check that the database is running, and that `POSTGRES_HOST` is `localhost` when the bot runs without Docker

**Slash commands don't show up**

- Send `!sync` in a server with the bot. Only the bot owner can do this
- Check the log for cogs that failed to load
- Invite the bot again with the `applications.commands` scope
- Restart Discord

**Slash commands show up twice**

- They're synced both globally and to your server. Send `!sync clear` to remove the copies from the server

**Prefix commands don't respond**

- Enable the Message Content intent in the Developer Portal and in `.env`
- Check the prefix of the server with `/settings prefix`, or mention the bot instead
- Check that the bot can read and send messages in the channel

**You want more details**

- `LOG_LEVEL=DEBUG` shows the debug messages of the bot
- `DEBUG_MODE=true` also shows more messages of discord.py and other libraries, and syncs the slash commands to
  `DEV_GUILD_ID` on startup

## Contributing

Found a bug in the template, or have an idea to improve it? Open an
[issue](https://github.com/vhjan/DiscordPyBotTemplate/issues) or a pull request. For questions about discord.py itself,
see the [documentation](https://discordpy.readthedocs.io/) or the [discord.py server](https://discord.gg/dpy).

## License

[MIT](LICENSE). You can use this template for any bot, including commercial and closed-source ones, as long as you keep
the copyright notice.

Created by [Jan Van Herck](https://github.com/vhjan), and built with
[discord.py](https://github.com/Rapptz/discord.py), [SQLAlchemy](https://www.sqlalchemy.org/),
[Alembic](https://alembic.sqlalchemy.org/), [Pydantic](https://docs.pydantic.dev/) and
[colorlog](https://github.com/borntyping/python-colorlog).
