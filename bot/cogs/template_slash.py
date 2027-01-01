"""
Template cog showing how to create slash commands.

Covers: options and choices, autocomplete, command groups, cooldowns, context menus,
user-installable commands, timestamps (discord.py 2.7+) and hybrid (slash + prefix) commands.

This is an example: copy it to a new file in bot/cogs/ and change it to create your own cog.
To try it as it is, remove it from IGNORED_COGS in your .env file.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/vhjan
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

if TYPE_CHECKING:
    from bot.core.bot import DiscordBot


class TemplateSlash(commands.Cog):
    """Template cog demonstrating slash commands."""

    def __init__(self, bot: DiscordBot):
        """
        Initialize the template slash cog.

        Args:
            bot: The bot instance
        """
        self.bot = bot

        # Context menus can't be defined with a decorator inside a cog, so create them here
        # and add them to the tree manually. They show up under "Apps" when right-clicking.
        self.user_info_menu = app_commands.ContextMenu(name="User Info", callback=self.user_info)
        self.quote_menu = app_commands.ContextMenu(name="Quote Message", callback=self.quote_message)
        self.bot.tree.add_command(self.user_info_menu)
        self.bot.tree.add_command(self.quote_menu)

    async def cog_unload(self) -> None:
        """Remove the context menus when the cog is unloaded (e.g. on /admin reload)."""
        self.bot.tree.remove_command(self.user_info_menu.name, type=self.user_info_menu.type)
        self.bot.tree.remove_command(self.quote_menu.name, type=self.quote_menu.type)

    # User-installable command: users can add the bot to their account and use this command
    # everywhere (any server, DMs, group DMs), not just in servers where the bot was added.
    # Requires "User Install" to be enabled under Installation in the Developer Portal.
    @app_commands.command(name="hello", description="Say hello to someone")
    @app_commands.allowed_installs(guilds=True, users=True)
    @app_commands.allowed_contexts(guilds=True, dms=True, private_channels=True)
    @app_commands.describe(user="The user to greet (optional)")
    async def hello(self, interaction: discord.Interaction, user: discord.User | None = None) -> None:
        """
        A simple slash command that greets a user.

        Args:
            interaction: The interaction
            user: Optional user to greet
        """
        target = user or interaction.user
        await interaction.response.send_message(f"👋 Hello, {target.mention}!")

    @app_commands.command(name="embed", description="Send a fancy embed message")
    @app_commands.describe(
        title="The title of the embed",
        description="The description of the embed",
        color="Hex color code (e.g., #FF5733)",
    )
    async def embed(
        self,
        interaction: discord.Interaction,
        title: app_commands.Range[str, 1, 256],
        description: app_commands.Range[str, 1, 4096],
        color: str | None = None,
    ) -> None:
        """
        Create and send an embed.

        Args:
            interaction: The interaction
            title: Embed title
            description: Embed description
            color: Optional hex color code
        """
        # Parse color if provided
        embed_color = discord.Color.blue()
        if color:
            try:
                embed_color = discord.Color.from_str(f"#{color.removeprefix('#')}")
            except ValueError:
                await interaction.response.send_message(
                    "❌ Invalid color code. Use hex format like #FF5733", ephemeral=True
                )
                return

        embed = discord.Embed(
            title=title,
            description=description,
            color=embed_color,
            timestamp=discord.utils.utcnow(),
        )
        embed.set_footer(text=f"Created by {interaction.user}", icon_url=interaction.user.display_avatar.url)

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="choice", description="Make a choice from options")
    @app_commands.describe(option="Choose an option")
    @app_commands.choices(
        option=[
            app_commands.Choice(name="Option 1", value="opt1"),
            app_commands.Choice(name="Option 2", value="opt2"),
            app_commands.Choice(name="Option 3", value="opt3"),
        ]
    )
    async def choice(self, interaction: discord.Interaction, option: app_commands.Choice[str]) -> None:
        """
        Demonstrate how to use choices in slash commands.

        Args:
            interaction: The interaction
            option: The selected choice
        """
        await interaction.response.send_message(f"You selected: **{option.name}** (value: `{option.value}`)")

    FRUITS = ["Apple", "Banana", "Cherry", "Grape", "Mango", "Orange", "Pear", "Pineapple", "Strawberry"]

    async def fruit_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        """
        Suggest options while the user is typing. Unlike choices, the user can still enter any value.

        Args:
            interaction: The interaction
            current: What the user has typed so far
        """
        matches = [fruit for fruit in self.FRUITS if current.lower() in fruit.lower()]
        return [app_commands.Choice(name=fruit, value=fruit) for fruit in matches][:25]  # Discord allows max 25

    @app_commands.command(name="fruit", description="Pick a fruit (autocomplete example)")
    @app_commands.describe(fruit="Start typing to see suggestions", amount="How many (1-10)")
    @app_commands.autocomplete(fruit=fruit_autocomplete)
    async def fruit(
        self, interaction: discord.Interaction, fruit: str, amount: app_commands.Range[int, 1, 10] = 1
    ) -> None:
        """
        Demonstrate autocomplete and Range (min/max values validated by Discord).

        Args:
            interaction: The interaction
            fruit: The chosen fruit
            amount: Number between 1 and 10
        """
        await interaction.response.send_message(f"🧺 You picked {amount}x {fruit}")

    @app_commands.command(name="timestamp", description="Show a date in all Discord timestamp styles")
    @app_commands.describe(when="Pick a date and time")
    async def timestamp(self, interaction: discord.Interaction, when: app_commands.Timestamp) -> None:
        """
        Demonstrate the Timestamp transformer (discord.py 2.7+), which converts a Discord timestamp input
        (`<t:1700000000:F>`) into a timezone-aware datetime. Type checkers see `when` as a datetime.

        Args:
            interaction: The interaction
            when: The chosen date and time
        """
        styles = {"t": "Short time", "T": "Long time", "d": "Short date", "D": "Long date", "f": "Short date/time"}
        styles |= {"F": "Long date/time", "R": "Relative"}
        lines = [f"`{style}` {name}: {discord.utils.format_dt(when, style)}" for style, name in styles.items()]
        await interaction.response.send_message("\n".join(lines))

    @app_commands.command(name="slow", description="A command with a cooldown")
    @app_commands.checks.cooldown(1, 10.0, key=lambda i: i.user.id)
    async def slow(self, interaction: discord.Interaction) -> None:
        """
        Per-command cooldown: once every 10 seconds per user.
        The global error handler (bot/core/tree.py) replies when the cooldown is active.

        Args:
            interaction: The interaction
        """
        await interaction.response.send_message("🐢 You can use this again in 10 seconds.")

    @commands.hybrid_command(name="echo", description="Repeat a message (works as /echo and !echo)")
    @app_commands.describe(text="The text to repeat")
    async def echo(self, ctx: commands.Context, *, text: commands.Range[str, 1, 2000]) -> None:
        """
        Hybrid command: registered both as a slash command and a prefix command.
        Use ctx.send/ctx.reply, they work for both invocation types.

        Args:
            ctx: The command context
            text: The text to repeat
        """
        await ctx.reply(text)

    async def user_info(self, interaction: discord.Interaction, member: discord.Member | discord.User) -> None:
        """
        User context menu: right-click a user > Apps > User Info.

        Args:
            interaction: The interaction
            member: The user that was right-clicked
        """
        embed = discord.Embed(title=member.display_name, color=member.color or discord.Color.blue())
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="ID", value=member.id)
        embed.add_field(name="Created", value=discord.utils.format_dt(member.created_at, "R"))
        if isinstance(member, discord.Member) and member.joined_at:
            embed.add_field(name="Joined", value=discord.utils.format_dt(member.joined_at, "R"))
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def quote_message(self, interaction: discord.Interaction, message: discord.Message) -> None:
        """
        Message context menu: right-click a message > Apps > Quote Message.

        Args:
            interaction: The interaction
            message: The message that was right-clicked
        """
        embed = discord.Embed(description=message.content or "*No text content*", timestamp=message.created_at)
        embed.set_author(name=message.author.display_name, icon_url=message.author.display_avatar.url)
        await interaction.response.send_message(f"Quote from {message.jump_url}", embed=embed)

    # Example of a command group
    group = app_commands.Group(name="example", description="Example command group")

    @group.command(name="subcommand", description="An example subcommand")
    @app_commands.describe(text="Some text to echo")
    async def subcommand(self, interaction: discord.Interaction, text: str) -> None:
        """
        Example subcommand within a group.

        Args:
            interaction: The interaction
            text: Text to echo back
        """
        await interaction.response.send_message(f"You said: {text}")

    @group.command(name="info", description="Show info about this group")
    async def group_info(self, interaction: discord.Interaction) -> None:
        """
        Show information about command groups.

        Args:
            interaction: The interaction
        """
        embed = discord.Embed(
            title="Command Groups",
            description=(
                "This is an example of a command group. "
                "Groups allow you to organize related commands together.\n\n"
                "Usage: `/example subcommand` or `/example info`"
            ),
            color=discord.Color.green(),
        )
        await interaction.response.send_message(embed=embed)


async def setup(bot: DiscordBot) -> None:
    """
    Load the TemplateSlash cog.

    Args:
        bot: The bot instance
    """
    await bot.add_cog(TemplateSlash(bot))
