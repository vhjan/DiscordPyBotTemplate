"""
Template cog showing how to use Discord UI components.

Covers:
- Classic views with buttons and selects (ui.View)
- Persistent buttons that keep working after a restart (ui.DynamicItem)
- Components v2 layouts with containers, sections, images and separators (ui.LayoutView, discord.py 2.6+)
- Modals with labels, selects, radio groups and checkboxes (discord.py 2.7+)

This is an example: copy it to a new file in bot/cogs/ and change it to create your own cog.
To try it as it is, remove it from IGNORED_COGS in your .env file.

Copyright (c) 2026 Jan Van Herck
GitHub: https://github.com/vhjan
"""

from __future__ import annotations

import contextlib
import re
from typing import TYPE_CHECKING

import discord
from discord import app_commands, ui
from discord.ext import commands

if TYPE_CHECKING:
    from bot.core.bot import DiscordBot


# ----------------------------------------------------------------------
# Classic view: buttons and a select menu
# ----------------------------------------------------------------------


class CounterView(ui.View):
    """A view with buttons and a select menu that only the user who ran the command can use."""

    def __init__(self, author: discord.abc.User):
        # After `timeout` seconds without interaction, on_timeout is called and the view stops listening
        super().__init__(timeout=120)
        self.author = author
        self.count = 0
        self.message: discord.Message | None = None

    def render(self) -> str:
        return f"Count: **{self.count}**"

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        """Called before every button/select callback. Return False to ignore the interaction."""
        if interaction.user.id != self.author.id:
            await interaction.response.send_message("❌ This isn't your counter!", ephemeral=True)
            return False
        return True

    async def on_timeout(self) -> None:
        """Disable all components when the view times out, so users can see it no longer works."""
        for item in self.children:
            if isinstance(item, (ui.Button, ui.Select)):
                item.disabled = True
        if self.message:
            with contextlib.suppress(discord.HTTPException):
                await self.message.edit(view=self)

    @ui.button(label="-1", style=discord.ButtonStyle.red)
    async def decrement(self, interaction: discord.Interaction, button: ui.Button) -> None:
        self.count -= 1
        await interaction.response.edit_message(content=self.render(), view=self)

    @ui.button(label="+1", style=discord.ButtonStyle.green)
    async def increment(self, interaction: discord.Interaction, button: ui.Button) -> None:
        self.count += 1
        await interaction.response.edit_message(content=self.render(), view=self)

    @ui.button(label="Reset", style=discord.ButtonStyle.grey)
    async def reset(self, interaction: discord.Interaction, button: ui.Button) -> None:
        self.count = 0
        await interaction.response.edit_message(content=self.render(), view=self)

    @ui.select(
        placeholder="Set the counter to...",
        options=[discord.SelectOption(label=str(n), value=str(n)) for n in (10, 50, 100)],
    )
    async def preset(self, interaction: discord.Interaction, select: ui.Select) -> None:
        self.count = int(select.values[0])
        await interaction.response.edit_message(content=self.render(), view=self)


# ----------------------------------------------------------------------
# Persistent button: works after a restart because its state lives in the custom_id
# ----------------------------------------------------------------------


class PersistentCounterButton(ui.DynamicItem[ui.Button], template=r"template-ui:counter:(?P<count>\d+)"):
    """
    A button that counts clicks. The count is stored in the custom_id (max 100 characters), so no database is
    needed and the button keeps working after the bot restarts.

    Dynamic items must be registered with `bot.add_dynamic_items(...)`, see TemplateUI.cog_load.
    For state that doesn't fit in the custom_id, store an ID in the custom_id and look up the rest in the database.
    """

    def __init__(self, count: int = 0):
        super().__init__(
            ui.Button(
                label=f"Clicked {count} times",
                style=discord.ButtonStyle.blurple,
                emoji="🔁",
                custom_id=f"template-ui:counter:{count}",
            )
        )
        self.count = count

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: ui.Button, match: re.Match[str], /
    ) -> PersistentCounterButton:
        """Recreate the button from the custom_id of the clicked button."""
        return cls(int(match["count"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        self.count += 1
        self.item.label = f"Clicked {self.count} times"
        self.custom_id = f"template-ui:counter:{self.count}"
        await interaction.response.edit_message(view=self.view)


# ----------------------------------------------------------------------
# Components v2: LayoutView
# ----------------------------------------------------------------------


class ProfileCard(ui.LayoutView):
    """
    A Components v2 layout. Unlike ui.View, you decide exactly where every component goes, and text and images
    can be mixed with buttons. Messages with a LayoutView can't have `content` or `embeds`, use TextDisplay instead.
    """

    def __init__(self, user: discord.Member | discord.User, bot_user: discord.ClientUser):
        super().__init__(timeout=600)
        self.user = user

        # A Section shows up to 3 text displays with an accessory (thumbnail or button) on the right
        header: ui.Section[ProfileCard] = ui.Section(
            ui.TextDisplay(f"## {user.display_name}"),
            ui.TextDisplay(f"-# @{user.name} · `{user.id}`"),
            accessory=ui.Thumbnail(user.display_avatar.url, description=f"Avatar of {user.display_name}"),
        )

        details = [f"**Account created:** {discord.utils.format_dt(user.created_at, 'R')}"]
        if isinstance(user, discord.Member) and user.joined_at:
            details.append(f"**Joined server:** {discord.utils.format_dt(user.joined_at, 'R')}")

        wave_button: ui.Button = ui.Button(label="Wave", emoji="👋", style=discord.ButtonStyle.primary)
        wave_button.callback = self.wave

        # A Container groups components in a box, optionally with a colored accent bar (like embeds)
        container = ui.Container(
            header,
            ui.Separator(spacing=discord.SeparatorSpacing.large),
            ui.TextDisplay("\n".join(details)),
            ui.MediaGallery(
                discord.MediaGalleryItem(user.display_avatar.url, description=user.display_name),
                discord.MediaGalleryItem(bot_user.display_avatar.url, description=bot_user.display_name),
            ),
            ui.Separator(visible=False),
            ui.ActionRow(
                wave_button,
                ui.Button(
                    label="discord.py docs", url="https://discordpy.readthedocs.io/en/stable/interactions/api.html"
                ),
            ),
            accent_colour=user.colour if user.colour.value else discord.Colour.blurple(),
        )
        self.add_item(container)

    async def wave(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(f"👋 {interaction.user.mention} waves at {self.user.mention}!")


# ----------------------------------------------------------------------
# Modal with the new components
# ----------------------------------------------------------------------


class FeedbackModal(ui.Modal, title="Send Feedback"):
    """
    A modal (pop-up form). Since discord.py 2.6/2.7, components are wrapped in a ui.Label, which allows
    selects, radio groups and checkboxes in modals, not just text inputs. A modal can have up to 5 components.
    """

    name: ui.Label[FeedbackModal] = ui.Label(
        text="Name",
        component=ui.TextInput(placeholder="What should we call you?", max_length=50, required=False),
    )
    feedback: ui.Label[FeedbackModal] = ui.Label(
        text="Feedback",
        description="What do you like or dislike about the bot?",
        component=ui.TextInput(style=discord.TextStyle.paragraph, max_length=1000),
    )
    rating: ui.Label[FeedbackModal] = ui.Label(
        text="Rating",
        component=ui.RadioGroup(
            options=[discord.RadioGroupOption(label="⭐" * n, value=str(n)) for n in range(5, 0, -1)],
        ),
    )
    topics: ui.Label[FeedbackModal] = ui.Label(
        text="Topics",
        description="What is your feedback about?",
        component=ui.CheckboxGroup(
            required=False,
            options=[
                discord.CheckboxGroupOption(label="Commands", value="commands"),
                discord.CheckboxGroupOption(label="Performance", value="performance"),
                discord.CheckboxGroupOption(label="Other", value="other"),
            ],
        ),
    )
    contact: ui.Label[FeedbackModal] = ui.Label(
        text="May we contact you about this?",
        component=ui.Checkbox(),
    )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        """Called when the user submits the modal. You must respond to the interaction here."""
        assert isinstance(self.name.component, ui.TextInput)
        assert isinstance(self.feedback.component, ui.TextInput)
        assert isinstance(self.rating.component, ui.RadioGroup)
        assert isinstance(self.topics.component, ui.CheckboxGroup)
        assert isinstance(self.contact.component, ui.Checkbox)

        embed = discord.Embed(title="Thanks for your feedback!", color=discord.Color.green())
        embed.add_field(name="Name", value=self.name.component.value or "Anonymous")
        embed.add_field(name="Rating", value="⭐" * int(self.rating.component.value or 0) or "None")
        embed.add_field(name="Topics", value=", ".join(self.topics.component.values) or "None")
        embed.add_field(name="Contact", value="Yes" if self.contact.component.value else "No")
        embed.add_field(name="Feedback", value=self.feedback.component.value, inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        """Called when on_submit raises an exception."""
        interaction.client.logger.error(f"Error in FeedbackModal: {error}", exc_info=error)
        if not interaction.response.is_done():
            await interaction.response.send_message("❌ Something went wrong.", ephemeral=True)


# ----------------------------------------------------------------------
# Cog
# ----------------------------------------------------------------------


class TemplateUI(commands.GroupCog, group_name="ui", group_description="UI component examples"):
    """Template cog demonstrating views, persistent buttons, layouts and modals."""

    def __init__(self, bot: DiscordBot):
        """
        Initialize the template UI cog.

        Args:
            bot: The bot instance
        """
        self.bot = bot
        super().__init__()

    async def cog_load(self) -> None:
        """Register dynamic items, so clicks on persistent buttons are handled (also after a restart)."""
        self.bot.add_dynamic_items(PersistentCounterButton)

    async def cog_unload(self) -> None:
        """Unregister dynamic items when the cog is unloaded."""
        self.bot.remove_dynamic_items(PersistentCounterButton)

    @app_commands.command(name="buttons", description="A counter with buttons and a select menu")
    async def buttons(self, interaction: discord.Interaction) -> None:
        """Send a classic view with buttons and a select menu."""
        view = CounterView(interaction.user)
        await interaction.response.send_message(view.render(), view=view)
        # Keep a reference to the message so the view can disable itself on timeout
        view.message = await interaction.original_response()

    @app_commands.command(name="persistent", description="A button that keeps working after a restart")
    async def persistent(self, interaction: discord.Interaction) -> None:
        """Send a persistent counter button."""
        view = ui.View(timeout=None)
        view.add_item(PersistentCounterButton())
        await interaction.response.send_message("Restart the bot and click the button again!", view=view)

    @app_commands.command(name="layout", description="A profile card built with Components v2")
    @app_commands.describe(user="The user to show (defaults to you)")
    async def layout(self, interaction: discord.Interaction, user: discord.Member | discord.User | None = None) -> None:
        """Send a Components v2 layout."""
        await interaction.response.send_message(view=ProfileCard(user or interaction.user, self.bot.user))

    @app_commands.command(name="form", description="Open a feedback form")
    async def form(self, interaction: discord.Interaction) -> None:
        """Open a modal. Showing a modal must be the first response to the interaction."""
        await interaction.response.send_modal(FeedbackModal())


async def setup(bot: DiscordBot) -> None:
    """
    Load the TemplateUI cog.

    Args:
        bot: The bot instance
    """
    await bot.add_cog(TemplateUI(bot))
