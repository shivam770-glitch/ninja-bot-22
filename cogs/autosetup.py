"""One-command setup: run the command inside a channel and that channel is used.

    goodbye auto      -> "just left" message + GOODBYE card in this channel
    invitelog auto    -> "New member on SERVER!" invite log in this channel
(`greet auto` for the welcome message lives in cogs/welcome.py)
"""
from __future__ import annotations

import aiohttp
import discord
from discord import ui
from discord.ext import commands

from utils import autochannels
from utils.cards import render_goodbye_card

BLACK = discord.Colour(0x000000)
NO_PING = discord.AllowedMentions.none()


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _view(title: str, body: str) -> ui.LayoutView:
    view = ui.LayoutView()
    c = ui.Container(accent_color=BLACK)
    c.add_item(ui.TextDisplay(f"**{title}**"))
    c.add_item(ui.Separator())
    c.add_item(ui.TextDisplay(body))
    view.add_item(c)
    return view


async def _avatar_bytes(member: discord.abc.User) -> bytes | None:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(member.display_avatar.replace(size=512, static_format="png").url) as r:
                return await r.read() if r.status == 200 else None
    except Exception:
        return None


class AutoSetup(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ───────────── goodbye ─────────────
    @commands.group(name="goodbye", aliases=["left", "bye"], invoke_without_command=True)
    @commands.guild_only()
    async def goodbye(self, ctx: commands.Context):
        await ctx.send(view=_view(
            "Goodbye Messages",
            f"`{ctx.prefix}goodbye auto` — use **this channel** for goodbye messages\n"
            f"`{ctx.prefix}goodbye test` — send a test goodbye card\n"
            f"`{ctx.prefix}goodbye disable` — turn goodbye messages off",
        ))

    @goodbye.command(name="auto", aliases=["setup", "set"])
    @commands.has_permissions(manage_guild=True)
    async def goodbye_auto(self, ctx: commands.Context):
        await autochannels.set_channel(ctx.guild.id, "goodbye", ctx.channel.id)
        await ctx.send(view=_view(
            "Goodbye channel set",
            f"Goodbye messages will now be sent in {ctx.channel.mention}.\n"
            f"Try it with `{ctx.prefix}goodbye test`.",
        ), allowed_mentions=NO_PING)

    @goodbye.command(name="disable", aliases=["off", "reset"])
    @commands.has_permissions(manage_guild=True)
    async def goodbye_disable(self, ctx: commands.Context):
        removed = await autochannels.clear_channel(ctx.guild.id, "goodbye")
        await ctx.send(view=_view("Goodbye", "Goodbye messages turned off." if removed else "Goodbye messages were not set up."))

    @goodbye.command(name="test")
    @commands.has_permissions(manage_guild=True)
    async def goodbye_test(self, ctx: commands.Context):
        channel_id = await autochannels.get_channel(ctx.guild.id, "goodbye")
        channel = ctx.guild.get_channel(channel_id) if channel_id else None
        if channel is None:
            return await ctx.send(view=_view("Goodbye", f"Not set up yet. Run `{ctx.prefix}goodbye auto` in the channel you want."))
        await self._send_goodbye(channel, ctx.author, ctx.guild.member_count or 1)
        await ctx.send(view=_view("Goodbye", f"Test goodbye sent to {channel.mention}."), allowed_mentions=NO_PING)

    async def _send_goodbye(self, channel: discord.abc.Messageable, member: discord.abc.User, count: int):
        guild = getattr(channel, "guild", None)
        server = guild.name if guild else "the server"
        avatar = await _avatar_bytes(member)
        card = await self.bot.loop.run_in_executor(
            None, render_goodbye_card, avatar, member.display_name, server, f"Member #{count} ({_ordinal(count)})"
        )
        await channel.send(
            content=f"**{member.name}** just left **{server}**. We now have **{count}** members.",
            file=discord.File(card, filename="goodbye.png"),
            allowed_mentions=NO_PING,
        )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        if member.bot:
            return
        channel_id = await autochannels.get_channel(member.guild.id, "goodbye")
        if not channel_id:
            return
        channel = member.guild.get_channel(channel_id)
        if channel is None:
            return
        try:
            await self._send_goodbye(channel, member, member.guild.member_count or 1)
        except Exception as err:
            print(f"[goodbye] failed: {err}")

    # ───────────── invite log ─────────────
    @commands.group(name="invitelog", aliases=["invlog", "invitelogger"], invoke_without_command=True)
    @commands.guild_only()
    async def invitelog(self, ctx: commands.Context):
        await ctx.send(view=_view(
            "Invite Log",
            f"`{ctx.prefix}invitelog auto` — use **this channel** for the invite log\n"
            f"`{ctx.prefix}invitelog disable` — turn the invite log off\n\n"
            "Shows who joined, who invited them and how many invites that person has. "
            "The bot needs **Manage Server** to read invite uses.",
        ))

    @invitelog.command(name="auto", aliases=["setup", "set"])
    @commands.has_permissions(manage_guild=True)
    async def invitelog_auto(self, ctx: commands.Context):
        await autochannels.set_channel(ctx.guild.id, "invitelog", ctx.channel.id)
        await ctx.send(view=_view(
            "Invite log channel set",
            f"New members and who invited them will now be posted in {ctx.channel.mention}.",
        ), allowed_mentions=NO_PING)

    @invitelog.command(name="disable", aliases=["off", "reset"])
    @commands.has_permissions(manage_guild=True)
    async def invitelog_disable(self, ctx: commands.Context):
        removed = await autochannels.clear_channel(ctx.guild.id, "invitelog")
        await ctx.send(view=_view("Invite Log", "Invite log turned off." if removed else "Invite log was not set up."))


async def setup(bot: commands.Bot):
    await bot.add_cog(AutoSetup(bot))
