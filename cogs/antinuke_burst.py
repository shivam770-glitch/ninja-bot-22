"""Antinuke burst detector.

Counts destructive audit-log actions per executor inside a rolling window and
bans the executor once a threshold is crossed. It runs next to the regular
antinuke modules and plugs into the same settings:

* works only in servers where Antinuke is enabled (``antinuke on``)
* respects the per-filter toggles and the shared per-feature whitelist
* the server owner and the bot itself are never touched
* alerts go to the Antinuke log channel configured for the server
"""
from __future__ import annotations

import logging
import time
from collections import defaultdict, deque

import discord
from discord.ext import commands

from utils.antinuke import (
    get_settings,
    init_db,
    is_exempt,
    is_filter_enabled,
    send_security_log,
)

LOGGER = logging.getLogger(__name__)

# ---------- CONFIGURATION ----------

WINDOW_SECONDS = 10
COOLDOWN_SECONDS = 30

# action -> (actions inside WINDOW_SECONDS that trigger a ban,
#            antinuke filter / whitelist feature key)
THRESHOLDS: dict[discord.AuditLogAction, tuple[int, str]] = {
    discord.AuditLogAction.channel_delete: (2, "channel_delete"),
    discord.AuditLogAction.role_delete: (2, "role_delete"),
    discord.AuditLogAction.ban: (3, "member_ban"),
    discord.AuditLogAction.kick: (3, "member_kick"),
    discord.AuditLogAction.channel_create: (4, "channel_create"),
    discord.AuditLogAction.role_create: (4, "role_create"),
    discord.AuditLogAction.webhook_create: (2, "webhook_create"),
    discord.AuditLogAction.webhook_delete: (2, "webhook_delete"),
    discord.AuditLogAction.bot_add: (2, "bot_add"),
}


class AntinukeBurst(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        # (guild_id, actor_id, action) -> monotonic timestamps
        self._history: dict[tuple, deque] = defaultdict(deque)
        self._last_trigger: dict[tuple[int, int], float] = {}
        self._seen_order: deque[int] = deque(maxlen=2000)
        self._seen_ids: set[int] = set()

    def _already_seen(self, entry_id: int) -> bool:
        if entry_id in self._seen_ids:
            return True
        if len(self._seen_order) == self._seen_order.maxlen:
            self._seen_ids.discard(self._seen_order[0])
        self._seen_order.append(entry_id)
        self._seen_ids.add(entry_id)
        return False

    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, entry: discord.AuditLogEntry):
        try:
            await self._process(entry)
        except Exception:
            LOGGER.exception("Antinuke burst handler crashed")

    async def _process(self, entry: discord.AuditLogEntry):
        guild = entry.guild
        if guild is None or entry.user_id is None:
            return
        rule = THRESHOLDS.get(entry.action)
        if rule is None:
            return
        threshold, feature = rule

        if self._already_seen(entry.id):
            return

        actor_id = entry.user_id
        if actor_id == getattr(self.bot.user, "id", None) or actor_id == guild.owner_id:
            return

        settings = await get_settings(guild.id)
        if not settings["enabled"] or not await is_filter_enabled(guild.id, feature):
            return
        if await is_exempt(guild.id, actor_id, feature):
            return

        now = time.monotonic()
        events = self._history[(guild.id, actor_id, entry.action)]
        while events and now - events[0] > WINDOW_SECONDS:
            events.popleft()
        events.append(now)
        if len(events) < threshold:
            return

        cooldown_key = (guild.id, actor_id)
        if now - self._last_trigger.get(cooldown_key, 0) < COOLDOWN_SECONDS:
            return
        self._last_trigger[cooldown_key] = now
        events.clear()

        reason = (
            f"{entry.action.name}: at least {threshold} actions "
            f"within {WINDOW_SECONDS} seconds"
        )
        result = await self._ban(guild, actor_id, reason)
        await send_security_log(
            self.bot,
            guild,
            event=f"Burst detected • {entry.action.name}",
            actor=entry.user or discord.Object(id=actor_id),
            target=f"{threshold}+ actions in {WINDOW_SECONDS}s",
            result=result,
        )

    async def _ban(self, guild: discord.Guild, actor_id: int, reason: str) -> str:
        me = guild.me
        if me is None or not me.guild_permissions.ban_members:
            return "CRITICAL: I am missing the Ban Members permission."

        member = guild.get_member(actor_id)
        if member is not None and member.top_role >= me.top_role:
            return (
                "CRITICAL: could not ban; the executor's top role is at or above mine. "
                "Move my role higher."
            )
        try:
            await guild.ban(
                discord.Object(id=actor_id),  # works even if they already left
                reason=f"Anti-Nuke: {reason}"[:500],
                delete_message_seconds=0,
            )
            return "Executor banned automatically."
        except discord.Forbidden:
            return "Discord refused the ban; check my permissions and role position."
        except discord.HTTPException as exc:
            return f"Ban request failed: {exc}"


async def setup(bot: commands.Bot):
    await init_db()
    await bot.add_cog(AntinukeBurst(bot))
