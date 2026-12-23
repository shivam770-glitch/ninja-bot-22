"""Announcement command.

    &announce #channel      (aliases: &ann, &announcement)

Supra replies with a button; the button opens a form (title, message, image, ping, footer).
The announcement is then posted to the chosen channel as a bordered card with an
underlined title, markdown body (bullets, bold, quotes, channel links) and optional image.
"""
import re

import discord
from discord import ui
from discord.ext import commands

from utils.config import OWNER_IDS, BOT_NAME

MAX_BODY = 3000


def _can_announce(member: discord.Member) -> bool:
    p = member.guild_permissions
    return member.id in OWNER_IDS or p.administrator or p.manage_guild or p.manage_messages


def _card(title: str, body: str, image: str | None, footer: str | None) -> ui.LayoutView:
    view = ui.LayoutView(timeout=None)
    c = ui.Container()          # no accent colour -> plain bordered card
    c.add_item(ui.TextDisplay(f"# __{title.upper()}__"))
    c.add_item(ui.TextDisplay(body))
    if image:
        c.add_item(ui.MediaGallery(discord.MediaGalleryItem(image)))
    c.add_item(ui.Separator())
    c.add_item(ui.TextDisplay(f"-# {footer or BOT_NAME}"))
    view.add_item(c)
    return view


class AnnounceModal(ui.Modal, title="New Announcement"):
    a_title = ui.TextInput(label="Title", max_length=100, placeholder="STAFF RECRUITMENT")
    a_body = ui.TextInput(
        label="Message (markdown supported)",
        style=discord.TextStyle.paragraph, max_length=MAX_BODY,
        placeholder="We're looking for **Trusted Staff**!\n\n**Requirements:**\n- Old ID\n- Active",
    )
    a_image = ui.TextInput(label="Image URL (optional)", required=False, max_length=500)
    a_ping = ui.TextInput(label="Ping (optional): everyone / here / role", required=False, max_length=40)
    a_footer = ui.TextInput(label="Footer (optional)", required=False, max_length=100)

    def __init__(self, channel: discord.TextChannel, author: discord.Member):
        super().__init__()
        self.channel = channel
        self.author = author

    async def on_submit(self, interaction: discord.Interaction):
        image = self.a_image.value.strip() or None
        if image and not re.match(r"^https?://", image):
            return await interaction.response.send_message("The image URL must start with `http(s)://`.", ephemeral=True)

        raw_ping = self.a_ping.value.strip()
        ping = raw_ping.lower().lstrip("@")
        ping_text, mentions = None, discord.AllowedMentions.none()
        role_to_ping: discord.Role | None = None
        me = interaction.guild.me
        can_mention_all = self.channel.permissions_for(me).mention_everyone
        if ping in ("everyone", "here"):
            if not can_mention_all:
                return await interaction.response.send_message("I need the `Mention Everyone` permission there.", ephemeral=True)
            ping_text, mentions = f"@{ping}", discord.AllowedMentions(everyone=True)
        elif raw_ping:
            # accepts a role ID, a role mention (<@&id>) or the exact role name
            m = re.search(r"\d{15,25}", raw_ping)
            if m:
                role_to_ping = interaction.guild.get_role(int(m.group()))
            else:
                role_to_ping = discord.utils.find(
                    lambda r: r.name.lower() == raw_ping.lstrip("@").lower(), interaction.guild.roles
                )
            if role_to_ping is None:
                return await interaction.response.send_message("That role was not found in this server (use the role ID or @role).", ephemeral=True)
            if role_to_ping.is_default():
                return await interaction.response.send_message("Use `everyone` to ping everyone.", ephemeral=True)
            ping_text, mentions = role_to_ping.mention, discord.AllowedMentions(roles=[role_to_ping])

        # A role only pings if it is mentionable, or the bot has Mention Everyone.
        reopen_role = False
        if role_to_ping is not None and not role_to_ping.mentionable and not can_mention_all:
            if me.guild_permissions.manage_roles and role_to_ping < me.top_role:
                try:
                    await role_to_ping.edit(mentionable=True, reason="Announcement ping")
                    reopen_role = True
                except discord.HTTPException:
                    pass
            if not reopen_role:
                return await interaction.response.send_message(
                    f"{role_to_ping.mention} is not mentionable, so it cannot be pinged. Give me the "
                    "`Mention Everyone` permission, or turn on \"Allow anyone to @mention this role\".",
                    ephemeral=True,
                    allowed_mentions=discord.AllowedMentions.none(),
                )

        try:
            if ping_text:
                await self.channel.send(ping_text, allowed_mentions=mentions)
            await self.channel.send(
                view=_card(self.a_title.value.strip(), self.a_body.value.strip(), image, self.a_footer.value.strip() or None),
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.Forbidden:
            return await interaction.response.send_message(f"I do not have permission to send messages in {self.channel.mention}.", ephemeral=True)
        except discord.HTTPException as e:
            return await interaction.response.send_message(f"Announcement failed: `{str(e)[:200]}`", ephemeral=True)
        finally:
            if reopen_role:
                try:
                    await role_to_ping.edit(mentionable=False, reason="Announcement ping done")
                except discord.HTTPException:
                    pass
        await interaction.response.send_message(f"Announcement sent to {self.channel.mention}.", ephemeral=True)


class StartView(ui.View):
    def __init__(self, channel: discord.TextChannel, author: discord.Member):
        super().__init__(timeout=300)
        self.channel, self.author = channel, author

    @ui.button(label="Write announcement", style=discord.ButtonStyle.primary)
    async def write(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user.id != self.author.id:
            return await interaction.response.send_message("This button is only for the person who ran the command.", ephemeral=True)
        await interaction.response.send_modal(AnnounceModal(self.channel, self.author))


class Announce(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="announce", aliases=["ann", "announcement"])
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def announce(self, ctx, channel: discord.TextChannel = None):
        """Post a styled announcement in any channel: announce #channel"""
        if not _can_announce(ctx.author):
            return await ctx.send("You need `Manage Server` or `Manage Messages` to make announcements.")
        channel = channel or ctx.channel
        me = ctx.guild.me
        perms = channel.permissions_for(me)
        if not (perms.view_channel and perms.send_messages):
            return await ctx.send(f"I need the `Send Messages` permission in {channel.mention}.")
        await ctx.send(f"Write your announcement for {channel.mention}:", view=StartView(channel, ctx.author))


async def setup(bot):
    await bot.add_cog(Announce(bot))
