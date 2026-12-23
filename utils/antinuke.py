from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import aiosqlite
import discord


DB_PATH = Path("db/antinuke.db")
LOGGER = logging.getLogger(__name__)

FILTERS = {
    "member_ban": "Member bans",
    "member_kick": "Member kicks",
    "member_unban": "Member unbans",
    "bot_add": "Bot additions",
    "invite_create": "Invite creation",
    "role_ping": "Role mentions",
    "channel_create": "Channel creation",
    "channel_delete": "Channel deletion",
    "channel_update": "Channel changes",
    "role_create": "Role creation",
    "role_delete": "Role deletion",
    "role_update": "Role changes",
    "member_role_update": "Dangerous role grants",
    "emoji_create": "Emoji creation",
    "emoji_delete": "Emoji deletion",
    "emoji_update": "Emoji changes",
    "sticker_create": "Sticker creation",
    "sticker_delete": "Sticker deletion",
    "sticker_update": "Sticker changes",
    "integration_update": "Integration changes",
    "guild_update": "Server changes",
    "webhook_update": "Webhook changes",
    "mention_everyone": "@everyone / @here mentions",
}

WHITELIST_FEATURES = (
    ("member_ban", "Anti Ban"),
    ("member_unban", "Anti Unban"),
    ("member_kick", "Anti Kick"),
    ("bot_add", "Anti Bot Add"),
    ("channel_create", "Anti Channel Create"),
    ("channel_delete", "Anti Channel Delete"),
    ("channel_update", "Anti Channel Update"),
    ("role_create", "Anti Role Create"),
    ("role_delete", "Anti Role Delete"),
    ("role_update", "Anti Role Update"),
    ("member_role_update", "Anti Member Update"),
    ("emoji_sticker_create", "Anti Emoji/Sticker Create"),
    ("emoji_sticker_delete", "Anti Emoji/Sticker Delete"),
    ("emoji_sticker_update", "Anti Emoji/Sticker Update"),
    ("mention_everyone", "Anti Everyone/Here Ping"),
    ("role_ping", "Anti Role Ping"),
    ("integration_update", "Anti Integration"),
    ("guild_update", "Anti Guild Update"),
    ("webhook_create", "Anti Webhook Create"),
    ("webhook_delete", "Anti Webhook Delete"),
    ("webhook_update", "Anti Webhook Update"),
    ("invite_create", "Anti Invite Create"),
    ("automod", "AutoMod"),
)
WHITELIST_FEATURE_KEYS = tuple(key for key, _ in WHITELIST_FEATURES)
_WHITELIST_EVENT_FEATURE = {
    "emoji_create": "emoji_sticker_create",
    "sticker_create": "emoji_sticker_create",
    "emoji_delete": "emoji_sticker_delete",
    "sticker_delete": "emoji_sticker_delete",
    "emoji_update": "emoji_sticker_update",
    "sticker_update": "emoji_sticker_update",
}


def whitelist_feature_for_event(event_name: str) -> str:
    """Map an antinuke event/filter name to the shared whitelist feature."""
    return _WHITELIST_EVENT_FEATURE.get(event_name, event_name)


async def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.executescript(
            """
            CREATE TABLE IF NOT EXISTS antinuke_settings (
                guild_id INTEGER PRIMARY KEY,
                enabled INTEGER NOT NULL DEFAULT 0,
                log_channel_id INTEGER,
                punishment TEXT NOT NULL DEFAULT 'timeout'
            );
            CREATE TABLE IF NOT EXISTS antinuke_filters (
                guild_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                PRIMARY KEY (guild_id, name)
            );
            CREATE TABLE IF NOT EXISTS antinuke_whitelist (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                added_by INTEGER NOT NULL,
                PRIMARY KEY (guild_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS antinuke_whitelist_features (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                feature TEXT NOT NULL,
                PRIMARY KEY (guild_id, user_id, feature)
            );
            CREATE TABLE IF NOT EXISTS antinuke_schema_migrations (
                name TEXT PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS antinuke_extra_owners (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                added_by INTEGER NOT NULL,
                PRIMARY KEY (guild_id, user_id)
            );
            """
        )
        async with db.execute(
            "SELECT 1 FROM antinuke_schema_migrations "
            "WHERE name='whitelist_features_v1'"
        ) as cursor:
            migrated = await cursor.fetchone()
        if migrated is None:
            # Existing whitelist entries used to bypass every security module.
            # Preserve that behavior on upgrade, then let admins narrow each
            # member's feature list from the new settings panel.
            await db.executemany(
                "INSERT OR IGNORE INTO antinuke_whitelist_features "
                "(guild_id, user_id, feature) "
                "SELECT guild_id, user_id, ? FROM antinuke_whitelist",
                [(feature,) for feature in WHITELIST_FEATURE_KEYS],
            )
            await db.execute(
                "INSERT INTO antinuke_schema_migrations (name) "
                "VALUES ('whitelist_features_v1')"
            )
        await db.commit()


async def get_settings(guild_id: int) -> dict:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT enabled, log_channel_id, punishment "
            "FROM antinuke_settings WHERE guild_id=?",
            (guild_id,),
        ) as cursor:
            row = await cursor.fetchone()
    if row is None:
        return {"enabled": False, "log_channel_id": None, "punishment": "timeout"}
    return {
        "enabled": bool(row[0]),
        "log_channel_id": row[1],
        "punishment": row[2],
    }


async def set_enabled(guild_id: int, enabled: bool) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "INSERT INTO antinuke_settings (guild_id, enabled) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET enabled=excluded.enabled",
            (guild_id, int(enabled)),
        )
        if enabled:
            await db.executemany(
                "INSERT OR IGNORE INTO antinuke_filters (guild_id, name, enabled) "
                "VALUES (?, ?, 1)",
                [(guild_id, name) for name in FILTERS],
            )
        await db.commit()


async def set_log_channel(guild_id: int, channel_id: int | None) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "INSERT INTO antinuke_settings (guild_id, log_channel_id) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET "
            "log_channel_id=excluded.log_channel_id",
            (guild_id, channel_id),
        )
        await db.commit()


async def set_punishment(guild_id: int, punishment: str) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "INSERT INTO antinuke_settings (guild_id, punishment) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET punishment=excluded.punishment",
            (guild_id, punishment),
        )
        await db.commit()


async def set_filter(guild_id: int, name: str, enabled: bool) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "INSERT INTO antinuke_filters (guild_id, name, enabled) VALUES (?, ?, ?) "
            "ON CONFLICT(guild_id, name) DO UPDATE SET enabled=excluded.enabled",
            (guild_id, name, int(enabled)),
        )
        await db.commit()


async def is_filter_enabled(guild_id: int, name: str) -> bool:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT enabled FROM antinuke_filters WHERE guild_id=? AND name=?",
            (guild_id, name),
        ) as cursor:
            row = await cursor.fetchone()
    return True if row is None else bool(row[0])


async def list_filters(guild_id: int) -> dict[str, bool]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT name, enabled FROM antinuke_filters WHERE guild_id=?",
            (guild_id,),
        ) as cursor:
            rows = await cursor.fetchall()
    configured = {name: bool(enabled) for name, enabled in rows}
    return {name: configured.get(name, True) for name in FILTERS}


async def is_exempt(
    guild_id: int,
    user_id: int,
    feature: str | None = None,
) -> bool:
    """True only if the user is whitelisted for this feature.

    Everyone not on the whitelist (extra owners included) gets punished.
    The server owner and the bot itself are skipped by the callers.
    """
    feature = whitelist_feature_for_event(feature) if feature else None
    async with aiosqlite.connect(str(DB_PATH)) as db:
        if feature is None:
            query = (
                "SELECT 1 FROM antinuke_whitelist_features "
                "WHERE guild_id=? AND user_id=? LIMIT 1"
            )
            params = (guild_id, user_id)
        else:
            query = (
                "SELECT 1 FROM antinuke_whitelist_features "
                "WHERE guild_id=? AND user_id=? AND feature=?"
            )
            params = (guild_id, user_id, feature)
        async with db.execute(query, params) as cursor:
            return await cursor.fetchone() is not None


async def is_whitelisted_for_feature(
    guild_id: int,
    user_id: int,
    feature: str,
) -> bool:
    feature = whitelist_feature_for_event(feature)
    if feature not in WHITELIST_FEATURE_KEYS:
        return False
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT 1 FROM antinuke_whitelist_features "
            "WHERE guild_id=? AND user_id=? AND feature=?",
            (guild_id, user_id, feature),
        ) as cursor:
            return await cursor.fetchone() is not None


async def is_extra_owner(guild_id: int, user_id: int) -> bool:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT 1 FROM antinuke_extra_owners WHERE guild_id=? AND user_id=?",
            (guild_id, user_id),
        ) as cursor:
            return await cursor.fetchone() is not None


async def add_whitelisted(
    guild_id: int,
    user_id: int,
    added_by: int,
    features: list[str] | tuple[str, ...] | None = None,
) -> None:
    requested = WHITELIST_FEATURE_KEYS if features is None else features
    selected = tuple(
        feature for feature in requested
        if feature in WHITELIST_FEATURE_KEYS
    )
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "INSERT INTO antinuke_whitelist (guild_id, user_id, added_by) "
            "VALUES (?, ?, ?) ON CONFLICT(guild_id, user_id) "
            "DO UPDATE SET added_by=excluded.added_by",
            (guild_id, user_id, added_by),
        )
        await db.execute(
            "DELETE FROM antinuke_whitelist_features WHERE guild_id=? AND user_id=?",
            (guild_id, user_id),
        )
        if selected:
            await db.executemany(
                "INSERT INTO antinuke_whitelist_features "
                "(guild_id, user_id, feature) VALUES (?, ?, ?)",
                [(guild_id, user_id, feature) for feature in selected],
            )
        else:
            await db.execute(
                "DELETE FROM antinuke_whitelist WHERE guild_id=? AND user_id=?",
                (guild_id, user_id),
            )
        await db.commit()


async def get_whitelisted_features(guild_id: int, user_id: int) -> set[str]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT feature FROM antinuke_whitelist_features "
            "WHERE guild_id=? AND user_id=? ORDER BY feature",
            (guild_id, user_id),
        ) as cursor:
            return {row[0] for row in await cursor.fetchall()}


async def remove_whitelisted(guild_id: int, user_id: int) -> bool:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cursor = await db.execute(
            "DELETE FROM antinuke_whitelist WHERE guild_id=? AND user_id=?",
            (guild_id, user_id),
        )
        await db.execute(
            "DELETE FROM antinuke_whitelist_features WHERE guild_id=? AND user_id=?",
            (guild_id, user_id),
        )
        await db.commit()
        return cursor.rowcount > 0


async def get_whitelisted(guild_id: int) -> list[int]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT user_id FROM antinuke_whitelist WHERE guild_id=? ORDER BY user_id",
            (guild_id,),
        ) as cursor:
            return [row[0] for row in await cursor.fetchall()]


async def clear_whitelist(guild_id: int) -> int:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "DELETE FROM antinuke_whitelist_features WHERE guild_id=?",
            (guild_id,),
        )
        cursor = await db.execute(
            "DELETE FROM antinuke_whitelist WHERE guild_id=?", (guild_id,)
        )
        await db.commit()
        return cursor.rowcount


async def add_extra_owner(guild_id: int, user_id: int, added_by: int) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "INSERT OR IGNORE INTO antinuke_extra_owners "
            "(guild_id, user_id, added_by) VALUES (?, ?, ?)",
            (guild_id, user_id, added_by),
        )
        await db.commit()


async def remove_extra_owner(guild_id: int, user_id: int) -> bool:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cursor = await db.execute(
            "DELETE FROM antinuke_extra_owners WHERE guild_id=? AND user_id=?",
            (guild_id, user_id),
        )
        await db.commit()
        return cursor.rowcount > 0


async def get_extra_owners(guild_id: int) -> list[int]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT user_id FROM antinuke_extra_owners "
            "WHERE guild_id=? ORDER BY user_id",
            (guild_id,),
        ) as cursor:
            return [row[0] for row in await cursor.fetchall()]


async def clear_extra_owners(guild_id: int) -> int:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cursor = await db.execute(
            "DELETE FROM antinuke_extra_owners WHERE guild_id=?", (guild_id,)
        )
        await db.commit()
        return cursor.rowcount


# Discord writes audit-log entries a little after the gateway event arrives.
# The old lookup only waited ~0.7s in total, so many real attacks were never
# matched to an executor and nobody got punished. Wait longer, with backoff.
AUDIT_DELAYS = (0.0, 0.3, 0.5, 0.8, 1.2, 1.6, 2.0)


async def find_audit_entry(
    guild: discord.Guild,
    action: discord.AuditLogAction,
    target_id: int | str | None = None,
    *,
    max_age_seconds: int = 15,
    exclude_ids=None,
    predicate=None,
    delays: tuple[float, ...] = AUDIT_DELAYS,
) -> discord.AuditLogEntry | None:
    """Return a recent audit-log event that matches the affected target.

    ``exclude_ids`` skips entries that were already handled, ``predicate`` is an
    extra filter ``entry -> bool`` and ``delays`` is the retry schedule.
    """
    me = guild.me
    if me is None or not me.guild_permissions.view_audit_log:
        LOGGER.warning(
            "Antinuke: bot lacks View Audit Log in guild %s; cannot find the executor.",
            guild.id,
        )
        return None

    exclude = exclude_ids if exclude_ids is not None else ()
    for delay in delays:
        if delay:
            await asyncio.sleep(delay)
        now = datetime.now(timezone.utc)
        try:
            async for entry in guild.audit_logs(limit=15, action=action):
                if entry.id in exclude:
                    continue
                created_at = entry.created_at
                if created_at.tzinfo is None:
                    created_at = created_at.replace(tzinfo=timezone.utc)
                age = (now - created_at).total_seconds()
                if age < -5 or age > max_age_seconds:
                    continue
                if target_id is not None:
                    target = getattr(entry, "target", None)
                    extra_channel = getattr(getattr(entry, "extra", None), "channel", None)
                    target_ids = {
                        getattr(target, "id", None),
                        getattr(target, "code", None),
                        getattr(target, "channel_id", None),
                        getattr(extra_channel, "id", None),
                    }
                    target_ids.discard(None)
                    if target_id not in target_ids:
                        continue
                if predicate is not None:
                    try:
                        if not predicate(entry):
                            continue
                    except Exception:
                        continue
                return entry
        except (discord.Forbidden, discord.HTTPException):
            return None
    return None


async def send_security_log(
    bot: discord.Client,
    guild: discord.Guild,
    *,
    event: str,
    actor: discord.abc.User | None,
    target: str,
    result: str,
) -> None:
    settings = await get_settings(guild.id)
    channel_id = settings["log_channel_id"]
    if not channel_id:
        return
    channel = bot.get_channel(channel_id)
    if channel is None:
        try:
            channel = await bot.fetch_channel(channel_id)
        except (discord.Forbidden, discord.NotFound, discord.HTTPException):
            return
    if getattr(channel, "guild", None) is None or channel.guild.id != guild.id:
        return

    actor_text = f"<@{actor.id}> (`{actor.id}`)" if actor else "Unverified"
    embed = discord.Embed(
        title=f"Antinuke • {event}",
        color=discord.Color.orange(),
        timestamp=datetime.now(timezone.utc),
    )
    embed.add_field(name="Executor", value=actor_text, inline=False)
    embed.add_field(name="Target", value=target[:1024] or "Unknown", inline=False)
    embed.add_field(name="Response", value=result[:1024] or "No action taken", inline=False)
    try:
        await channel.send(
            embed=embed,
            allowed_mentions=discord.AllowedMentions.none(),
        )
    except (discord.Forbidden, discord.HTTPException):
        LOGGER.debug("Could not send antinuke log for guild %s", guild.id)


async def _remove_bot(guild: discord.Guild, bot_user: discord.abc.User, reason: str) -> str:
    """Remove a rogue bot. Ban first; if its role sits above ours (Discord refuses the
    ban), delete its integration instead, which kicks the bot regardless of hierarchy."""
    try:
        await guild.ban(bot_user, reason=reason, delete_message_seconds=0)
        return "Bot executor banned (bots cannot be timed out)."
    except discord.Forbidden:
        pass
    try:
        for integration in await guild.integrations():
            app = getattr(integration, "application", None)
            app_user = getattr(app, "user", None)
            if app_user is not None and app_user.id == bot_user.id:
                await integration.delete(reason=reason)
                return "Bot executor removed by deleting its integration (its role was above mine)."
    except (discord.Forbidden, discord.HTTPException):
        LOGGER.warning("Antinuke: could not delete integration for bot %s", bot_user.id, exc_info=True)
    return ("Discord refused to remove the bot: it needs Manage Server, and my role must be "
            "above the bot's role. Remove that bot manually NOW.")


async def apply_punishment(
    guild: discord.Guild,
    actor: discord.abc.User,
    reason: str,
) -> str:
    settings = await get_settings(guild.id)
    if actor.id == guild.owner_id:
        return "Protected server owner; no punishment applied."

    try:
        if settings["punishment"] == "ban":
            if getattr(actor, "bot", False):
                return await _remove_bot(guild, actor, reason)
            await guild.ban(actor, reason=reason, delete_message_seconds=0)
            return "Executor banned."

        member = guild.get_member(actor.id)
        if member is None:
            try:
                member = await guild.fetch_member(actor.id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return "Could not find executor in the server; no punishment applied."
        if member.bot:
            # Discord cannot time out bots, so a non-whitelisted bot is removed instead.
            return await _remove_bot(guild, member, reason)
        try:
            await member.timeout(timedelta(minutes=60), reason=reason)
            return "Executor timed out for 60 minutes."
        except discord.Forbidden:
            # Timeout is refused for Administrators; escalate to a ban.
            await guild.ban(member, reason=reason, delete_message_seconds=0)
            return "Timeout was refused by Discord, so the executor was banned."
    except discord.Forbidden:
        return "Discord refused the punishment; move the bot's role above the executor's role."
    except discord.HTTPException:
        return "Punishment request failed; review the server audit log."
    except Exception:
        LOGGER.exception("Antinuke: unexpected error while punishing %s", actor.id)
        return "Punishment failed unexpectedly; check the bot console."

