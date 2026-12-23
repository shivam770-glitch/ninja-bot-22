"""Boost announcements.

When a member boosts the server, Supra posts a thank-you card in the boost channel:

    <icon> **Name** just boosted **Server**!
    We now have **44** boosts and are at **Tier 3**!
    Thank you so much @Name - you're amazing! ✅

Commands (Manage Server):  boost setup #channel | boost disable | boost test | boost status
"""
from __future__ import annotations

import json
import os

import discord
from discord import ui
from discord.ext import commands

from utils.config import OWNER_IDS
from XEON.emojis import E as _EMGR

DATA_FILE = "data/boost.json"


def _load() -> dict:
    try:
        if os.path.exists(DATA_FILE):
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        print(f"[boost] load error: {e}")
    return {}


def _save(data: dict):
    try:
        os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
        tmp = DATA_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, DATA_FILE)
    except Exception as e:
        print(f"[boost] save error: {e}")


def _card(member: discord.Member, guild: discord.Guild) -> ui.LayoutView:
    view = ui.LayoutView(timeout=None)
    view.add_item(ui.Container(ui.TextDisplay(
        f"{_EMGR['CAT_BOOST']} **{discord.utils.escape_markdown(member.display_name)}** "
        f"just boosted **{discord.utils.escape_markdown(guild.name)}**!\n"
        f"We now have **{guild.premium_subscription_count}** boosts and are at **Tier {guild.premium_tier}**!\n"
        f"Thank you so much {member.mention} — you're amazing! {_EMGR['SUCCESS']}"
    )))
    return view


class Boost(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.data: dict = _load()

    @staticmethod
    def _can_manage(ctx: commands.Context) -> bool:
        return ctx.author.id in OWNER_IDS or ctx.author.guild_permissions.manage_guild

    async def _announce(self, member: discord.Member):
        channel_id = self.data.get(str(member.guild.id), {}).get("channel")
        channel = member.guild.get_channel(channel_id or 0)
        if channel is None:
            return False
        try:
            await channel.send(view=_card(member, member.guild),
                               allowed_mentions=discord.AllowedMentions(users=[member]))
            return True
        except discord.HTTPException as e:
            print(f"[boost] could not announce in {member.guild.id}: {e}")
            return False

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.premium_since is None and after.premium_since is not None:
            await self._announce(after)

    @commands.group(name="boost", aliases=["boostmsg", "boostmessage"], invoke_without_command=True)
    @commands.guild_only()
    async def boost(self, ctx: commands.Context):
        p = ctx.prefix
        await ctx.send(
            "**Boost Messages**\n"
            f"`{p}boost setup #channel` - post a thank-you card there when someone boosts\n"
            f"`{p}boost test` - preview the card with yourself\n"
            f"`{p}boost status` - show the current channel\n"
            f"`{p}boost disable` - turn boost messages off")

    @boost.command(name="setup", aliases=["set", "channel"])
    async def boost_setup(self, ctx: commands.Context, channel: discord.TextChannel = None):
        if not self._can_manage(ctx):
            return await ctx.send("You need the `Manage Server` permission.")
        channel = channel or ctx.channel
        perms = channel.permissions_for(ctx.guild.me)
        if not (perms.view_channel and perms.send_messages):
            return await ctx.send(f"I need `Send Messages` in {channel.mention}.")
        self.data[str(ctx.guild.id)] = {"channel": channel.id}
        _save(self.data)
        await ctx.send(f"Boost messages will be posted in {channel.mention}. Try `{ctx.prefix}boost test`.")

    @boost.command(name="disable", aliases=["off", "reset"])
    async def boost_disable(self, ctx: commands.Context):
        if not self._can_manage(ctx):
            return await ctx.send("You need the `Manage Server` permission.")
        self.data.pop(str(ctx.guild.id), None)
        _save(self.data)
        await ctx.send("Boost messages are turned off.")

    @boost.command(name="status")
    async def boost_status(self, ctx: commands.Context):
        cid = self.data.get(str(ctx.guild.id), {}).get("channel")
        ch = ctx.guild.get_channel(cid or 0)
        await ctx.send(f"Boost messages: {'ON in ' + ch.mention if ch else 'OFF'}\n"
                       f"Server boosts: **{ctx.guild.premium_subscription_count}** (Tier {ctx.guild.premium_tier})")

    @boost.command(name="test")
    async def boost_test(self, ctx: commands.Context):
        if not self._can_manage(ctx):
            return await ctx.send("You need the `Manage Server` permission.")
        if not await self._announce(ctx.author):
            return await ctx.send(f"Boost messages are not set up. Run `{ctx.prefix}boost setup #channel` first.")
        await ctx.message.add_reaction("✅")


async def setup(bot: commands.Bot):
    await bot.add_cog(Boost(bot))
