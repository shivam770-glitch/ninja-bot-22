"""Temporary roles.

    &temprole @member @role 2h [reason]     give a role that is removed automatically
    &temprole remove @member @role          take it back early
    &temprole list [@member]                active temporary roles
    Durations: 30m, 2h, 1d, 1w, or combined like 1d12h (1 minute to 365 days).
"""
from __future__ import annotations

import json
import os
import re
import time

import discord
from discord.ext import commands, tasks

from utils.config import OWNER_IDS

DATA_FILE = "data/temproles.json"
DUR_RE = re.compile(r"(\d+)\s*([smhdw])", re.I)
UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
MIN_SECONDS, MAX_SECONDS = 60, 365 * 86400
NO_PING = discord.AllowedMentions.none()


def parse_duration(text: str) -> int | None:
    text = text.strip().lower().replace(" ", "")
    if not text or "".join(f"{n}{u}" for n, u in DUR_RE.findall(text)) != text:
        return None
    return sum(int(n) * UNITS[u.lower()] for n, u in DUR_RE.findall(text))


def fmt_duration(seconds: int) -> str:
    parts = []
    for name, size in (("d", 86400), ("h", 3600), ("m", 60)):
        if seconds >= size:
            parts.append(f"{seconds // size}{name}")
            seconds %= size
    return " ".join(parts) or "<1m"


def _load() -> list:
    try:
        if os.path.exists(DATA_FILE):
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        print(f"[temprole] load error: {e}")
    return []


def _save(data: list):
    try:
        os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
        tmp = DATA_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, DATA_FILE)
    except Exception as e:
        print(f"[temprole] save error: {e}")


class TempRole(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.entries: list[dict] = _load()      # {guild, user, role, expires, by}
        self.expire_loop.start()

    def cog_unload(self):
        self.expire_loop.cancel()

    # ───────────────────────── expiry ─────────────────────────
    async def _remove(self, entry: dict, reason: str):
        guild = self.bot.get_guild(entry["guild"])
        if guild:
            role = guild.get_role(entry["role"])
            member = guild.get_member(entry["user"])
            if role and member and role in member.roles:
                try:
                    await member.remove_roles(role, reason=reason)
                except discord.HTTPException as e:
                    print(f"[temprole] could not remove {role.id} from {member.id}: {e}")
                    return False
        return True

    @tasks.loop(seconds=30)
    async def expire_loop(self):
        now = time.time()
        due = [e for e in self.entries if e["expires"] <= now]
        for e in due:
            if await self._remove(e, "Temporary role expired"):
                self.entries.remove(e)
        if due:
            _save(self.entries)

    @expire_loop.before_loop
    async def _before(self):
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        before = len(self.entries)
        self.entries = [e for e in self.entries if not (e["guild"] == member.guild.id and e["user"] == member.id)]
        if len(self.entries) != before:
            _save(self.entries)

    # ───────────────────────── checks ─────────────────────────
    @staticmethod
    def _allowed(ctx: commands.Context) -> bool:
        return ctx.author.id in OWNER_IDS or ctx.author.guild_permissions.manage_roles

    def _problem(self, ctx: commands.Context, member: discord.Member, role: discord.Role) -> str | None:
        me = ctx.guild.me
        if role.is_default() or role.managed:
            return "That role cannot be assigned manually."
        if role >= me.top_role:
            return "That role is higher than (or equal to) my top role."
        if ctx.author.id not in OWNER_IDS and ctx.author.id != ctx.guild.owner_id and role >= ctx.author.top_role:
            return "That role is higher than (or equal to) your top role."
        return None

    def _find(self, guild_id: int, user_id: int, role_id: int) -> dict | None:
        return next((e for e in self.entries if e["guild"] == guild_id and e["user"] == user_id and e["role"] == role_id), None)

    # ───────────────────────── commands ─────────────────────────
    @commands.group(name="temprole", aliases=["trole", "temporaryrole"], invoke_without_command=True)
    @commands.guild_only()
    async def temprole(self, ctx: commands.Context, member: discord.Member = None,
                       role: discord.Role = None, duration: str = None, *, reason: str = None):
        if member is None or role is None or duration is None:
            p = ctx.prefix
            return await ctx.send(
                "**Temporary Roles**\n"
                f"`{p}temprole @member @role <duration> [reason]` - e.g. `{p}temprole @Sam @VIP 2h`\n"
                f"`{p}temprole remove @member @role` - take it back early\n"
                f"`{p}temprole list [@member]` - active temporary roles\n"
                "Durations: `30m`, `2h`, `1d`, `1w` or combined `1d12h` (1 minute - 365 days).")
        if not self._allowed(ctx):
            return await ctx.send("You need the `Manage Roles` permission.")
        seconds = parse_duration(duration)
        if seconds is None:
            return await ctx.send("Invalid duration. Examples: `30m`, `2h`, `1d`, `1d12h`.")
        if not MIN_SECONDS <= seconds <= MAX_SECONDS:
            return await ctx.send("Duration must be between 1 minute and 365 days.")
        problem = self._problem(ctx, member, role)
        if problem:
            return await ctx.send(problem)

        existing = self._find(ctx.guild.id, member.id, role.id)
        if role in member.roles and existing is None:
            return await ctx.send(f"{member.mention} already has {role.mention} permanently.", allowed_mentions=NO_PING)

        expires = int(time.time()) + seconds
        try:
            if role not in member.roles:
                await member.add_roles(role, reason=f"Temp role by {ctx.author} for {fmt_duration(seconds)}"
                                                    + (f": {reason}" if reason else ""))
        except discord.Forbidden:
            return await ctx.send("I do not have permission to give that role.")
        except discord.HTTPException as e:
            return await ctx.send(f"Could not give the role: `{str(e)[:150]}`")

        if existing:
            existing["expires"], existing["by"] = expires, ctx.author.id
        else:
            self.entries.append({"guild": ctx.guild.id, "user": member.id, "role": role.id,
                                 "expires": expires, "by": ctx.author.id})
        _save(self.entries)
        await ctx.send(
            f"{member.mention} now has {role.mention} for **{fmt_duration(seconds)}** "
            f"(ends <t:{expires}:R>)." + (f"\nReason: {reason}" if reason else ""),
            allowed_mentions=NO_PING)

    @temprole.command(name="remove", aliases=["rm", "revoke", "end"])
    async def temprole_remove(self, ctx: commands.Context, member: discord.Member, role: discord.Role):
        if not self._allowed(ctx):
            return await ctx.send("You need the `Manage Roles` permission.")
        entry = self._find(ctx.guild.id, member.id, role.id)
        if entry is None:
            return await ctx.send(f"{member.mention} has no temporary {role.mention}.", allowed_mentions=NO_PING)
        if not await self._remove(entry, f"Temp role ended early by {ctx.author}"):
            return await ctx.send("I could not remove that role (check my permissions and role position).")
        self.entries.remove(entry)
        _save(self.entries)
        await ctx.send(f"Removed {role.mention} from {member.mention}.", allowed_mentions=NO_PING)

    @temprole.command(name="list", aliases=["all", "show"])
    async def temprole_list(self, ctx: commands.Context, member: discord.Member = None):
        items = [e for e in self.entries if e["guild"] == ctx.guild.id and (member is None or e["user"] == member.id)]
        if not items:
            return await ctx.send("No active temporary roles.")
        items.sort(key=lambda e: e["expires"])
        lines = [f"<@{e['user']}> • <@&{e['role']}> • ends <t:{e['expires']}:R>" for e in items[:25]]
        if len(items) > 25:
            lines.append(f"...and {len(items) - 25} more.")
        await ctx.send("**Temporary Roles**\n" + "\n".join(lines), allowed_mentions=NO_PING)


async def setup(bot: commands.Bot):
    await bot.add_cog(TempRole(bot))
