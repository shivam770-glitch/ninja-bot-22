from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from io import BytesIO

import discord
from discord.ext import commands

from utils.antinuke import (
    apply_punishment,
    find_audit_entry,
    get_settings,
    init_db,
    is_exempt,
    is_filter_enabled,
    send_security_log,
    whitelist_feature_for_event,
)


LOGGER = logging.getLogger(__name__)

# During a mass-nuke the same executor triggers dozens of events. Punish them
# once, then only roll back the rest (saves API calls and rate limits).
_PUNISH_COOLDOWN_SECONDS = 20

_DANGEROUS_PERMISSIONS = discord.Permissions(
    administrator=True,
    ban_members=True,
    kick_members=True,
    manage_guild=True,
    manage_channels=True,
    manage_roles=True,
    manage_webhooks=True,
    mention_everyone=True,
).value


class AntinukeModules(commands.Cog):
    """Audit-log-backed protection handlers for destructive server actions."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._seen_ids: set[int] = set()
        self._seen_order: deque[int] = deque(maxlen=2048)
        self._integration_snapshots: dict[int, dict[int, tuple]] = {}
        self._recent_punishments: dict[tuple[int, int], tuple[float, str]] = {}

    async def _punish_once(
        self,
        guild: discord.Guild,
        actor: discord.abc.User,
        event_name: str,
    ) -> str:
        key = (guild.id, actor.id)
        now = time.monotonic()
        recent = self._recent_punishments.get(key)
        if recent is not None and now - recent[0] < _PUNISH_COOLDOWN_SECONDS:
            return recent[1]
        result = await apply_punishment(
            guild,
            actor,
            f"Unapproved antinuke action: {event_name}",
        )
        self._recent_punishments[key] = (now, result)
        if len(self._recent_punishments) > 512:
            cutoff = now - _PUNISH_COOLDOWN_SECONDS
            self._recent_punishments = {
                k: v for k, v in self._recent_punishments.items() if v[0] >= cutoff
            }
        return result

    @staticmethod
    async def _run_rollback(rollback, success_text: str) -> str:
        if rollback is None:
            return "No automatic recovery for this event."
        try:
            await rollback()
            return success_text
        except Exception:
            # Never let a failed rollback stop the punishment/log that follows.
            LOGGER.warning("Antinuke rollback failed", exc_info=True)
            return "Automatic recovery failed; check the bot's permissions and audit log."

    def _already_handled(self, entry: discord.AuditLogEntry) -> bool:
        if entry.id in self._seen_ids:
            return True
        if len(self._seen_order) == self._seen_order.maxlen:
            oldest = self._seen_order[0]
            self._seen_ids.discard(oldest)
        self._seen_order.append(entry.id)
        self._seen_ids.add(entry.id)
        return False

    async def _handle(
        self,
        guild: discord.Guild,
        *,
        filter_name: str,
        action: discord.AuditLogAction,
        target_id: int | str | None,
        event_name: str,
        target_label: str,
        rollback=None,
        entry: discord.AuditLogEntry | None = None,
        whitelist_feature: str | None = None,
    ):
        try:
            await self._handle_inner(
                guild,
                filter_name=filter_name,
                action=action,
                target_id=target_id,
                event_name=event_name,
                target_label=target_label,
                rollback=rollback,
                entry=entry,
                whitelist_feature=whitelist_feature,
            )
        except Exception:
            LOGGER.exception("Antinuke handler crashed for %s in guild %s", event_name, guild.id)

    async def _handle_inner(
        self,
        guild: discord.Guild,
        *,
        filter_name: str,
        action: discord.AuditLogAction,
        target_id: int | str | None,
        event_name: str,
        target_label: str,
        rollback=None,
        entry: discord.AuditLogEntry | None = None,
        whitelist_feature: str | None = None,
    ):
        settings = await get_settings(guild.id)
        if not settings["enabled"] or not await is_filter_enabled(guild.id, filter_name):
            return

        if entry is None:
            entry = await find_audit_entry(
                guild,
                action,
                target_id,
                exclude_ids=self._seen_ids,
            )
        if entry is None:
            LOGGER.warning(
                "Antinuke: no audit-log entry found for '%s' in guild %s "
                "(check the bot's View Audit Log permission).",
                event_name,
                guild.id,
            )
            return
        if self._already_handled(entry):
            return

        actor = entry.user
        if actor is None or actor.id == getattr(self.bot.user, "id", None):
            return
        if actor.id == guild.owner_id or await is_exempt(
            guild.id,
            actor.id,
            whitelist_feature or whitelist_feature_for_event(filter_name),
        ):
            return

        # Stop the attacker FIRST, then clean up after them.
        punishment = await self._punish_once(guild, actor, event_name)
        recovery = await self._run_rollback(
            rollback, "The change was reverted where possible."
        )
        await send_security_log(
            self.bot,
            guild,
            event=event_name,
            actor=actor,
            target=target_label,
            result=f"{recovery} {punishment}",
        )

    async def _handle_direct(
        self,
        guild: discord.Guild,
        actor: discord.abc.User,
        *,
        filter_name: str,
        event_name: str,
        target_label: str,
        rollback=None,
    ):
        try:
            settings = await get_settings(guild.id)
            if not settings["enabled"] or not await is_filter_enabled(guild.id, filter_name):
                return
            if actor.id == guild.owner_id or actor.id == getattr(self.bot.user, "id", None):
                return
            if await is_exempt(
                guild.id,
                actor.id,
                whitelist_feature_for_event(filter_name),
            ):
                return

            recovery = await self._run_rollback(rollback, "The message was removed.")
            punishment = await self._punish_once(guild, actor, event_name)
            await send_security_log(
                self.bot,
                guild,
                event=event_name,
                actor=actor,
                target=target_label,
                result=f"{recovery} {punishment}",
            )
        except Exception:
            LOGGER.exception("Antinuke direct handler crashed for %s in guild %s", event_name, guild.id)

    @staticmethod
    async def _delete_channel(channel: discord.abc.GuildChannel):
        await channel.delete(reason="Antinuke: channel created by a non-exempt executor")

    @staticmethod
    async def _restore_deleted_channel(channel: discord.abc.GuildChannel):
        await channel.clone(reason="Antinuke: restore deleted channel")

    @staticmethod
    async def _delete_role(role: discord.Role):
        await role.delete(reason="Antinuke: role created by a non-exempt executor")

    @staticmethod
    async def _restore_deleted_role(role: discord.Role):
        guild = role.guild
        recreated = await guild.create_role(
            name=role.name,
            permissions=role.permissions,
            color=role.color,
            hoist=role.hoist,
            mentionable=role.mentionable,
            reason="Antinuke: restore deleted role",
        )
        await recreated.edit(position=role.position, reason="Antinuke: restore role position")

    @staticmethod
    async def _restore_channel(before: discord.abc.GuildChannel, after: discord.abc.GuildChannel):
        values = {"name": before.name}
        if before.overwrites != after.overwrites:
            values["overwrites"] = before.overwrites
        if before.category_id != after.category_id:
            values["category"] = before.category

        for attribute in (
            "topic",
            "nsfw",
            "slowmode_delay",
            "bitrate",
            "user_limit",
            "rtc_region",
            "video_quality_mode",
        ):
            if hasattr(before, attribute) and getattr(before, attribute) != getattr(after, attribute):
                values[attribute] = getattr(before, attribute)
        await after.edit(**values, reason="Antinuke: revert unapproved channel update")

    @staticmethod
    async def _restore_role(before: discord.Role, after: discord.Role):
        await after.edit(
            name=before.name,
            permissions=before.permissions,
            color=before.color,
            hoist=before.hoist,
            mentionable=before.mentionable,
            position=before.position,
            reason="Antinuke: revert unapproved role update",
        )

    @staticmethod
    async def _restore_guild_name(before: discord.Guild, after: discord.Guild):
        changes = {}
        if before.name != after.name:
            changes["name"] = before.name
        if before.description != after.description:
            changes["description"] = before.description
        if changes:
            await after.edit(**changes, reason="Antinuke: revert unapproved server update")

    @staticmethod
    async def _restore_deleted_emoji(guild: discord.Guild, emoji: discord.Emoji):
        image = await emoji.url.read()
        await guild.create_custom_emoji(
            name=emoji.name,
            image=image,
            roles=emoji.roles,
            reason="Antinuke: restore deleted emoji",
        )

    @staticmethod
    async def _restore_deleted_sticker(
        guild: discord.Guild, sticker: discord.GuildSticker
    ):
        image = await sticker.url.read()
        sticker_format = getattr(sticker, "format", None)
        format_name = getattr(sticker_format, "name", "png").lower()
        extension = {
            "png": "png",
            "apng": "png",
            "lottie": "json",
            "gif": "gif",
        }.get(format_name, "png")
        sticker_file = discord.File(
            BytesIO(image),
            filename=f"{sticker.name}.{extension}",
        )
        await guild.create_sticker(
            name=sticker.name,
            description=getattr(sticker, "description", None) or "",
            emoji=getattr(sticker, "emoji", None) or "✅",
            file=sticker_file,
            reason="Antinuke: restore deleted sticker",
        )

    @staticmethod
    async def _integration_snapshot(guild: discord.Guild) -> dict[int, tuple]:
        integrations = await guild.integrations()
        snapshot = {}
        for integration in integrations:
            role = getattr(integration, "role", None)
            account = getattr(integration, "account", None)
            user = getattr(integration, "user", None)
            snapshot[integration.id] = (
                getattr(integration, "name", None),
                str(getattr(integration, "type", "")),
                bool(getattr(integration, "enabled", False)),
                bool(getattr(integration, "enable_emoticons", False)),
                getattr(role, "id", None),
                getattr(integration, "expire_behavior", None),
                getattr(integration, "expire_grace_period", None),
                getattr(account, "id", None),
                getattr(account, "name", None),
                getattr(user, "id", None),
                tuple(getattr(integration, "scopes", ()) or ()),
            )
        return snapshot

    async def _cache_integrations(self, guild: discord.Guild) -> None:
        try:
            self._integration_snapshots[guild.id] = await self._integration_snapshot(guild)
        except (discord.Forbidden, discord.HTTPException, AttributeError):
            # Without Manage Server or a successful API response, integration
            # changes cannot be attributed safely.
            self._integration_snapshots.pop(guild.id, None)

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User):
        async def unban():
            await guild.unban(user, reason="Antinuke: revert unapproved ban")

        await self._handle(
            guild,
            filter_name="member_ban",
            action=discord.AuditLogAction.ban,
            target_id=user.id,
            event_name="Member ban",
            target_label=f"{user} (`{user.id}`)",
            rollback=unban,
        )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        guild = member.guild
        # Cheap gate first: every member leaving would otherwise cost audit-log calls.
        settings = await get_settings(guild.id)
        if not settings["enabled"] or not await is_filter_enabled(guild.id, "member_kick"):
            return

        # A ban produces a "ban" audit entry, never a "kick" one, so the kick
        # lookup alone is enough to tell the two apart.
        kick_entry = await find_audit_entry(
            guild,
            discord.AuditLogAction.kick,
            member.id,
            max_age_seconds=10,
            exclude_ids=self._seen_ids,
            delays=(0.0, 0.4, 0.9, 1.5),
        )
        if kick_entry is not None:
            await self._handle(
                member.guild,
                filter_name="member_kick",
                action=discord.AuditLogAction.kick,
                target_id=member.id,
                event_name="Member kick",
                target_label=f"{member} (`{member.id}`)",
                entry=kick_entry,
            )
        # A gateway member-remove event does not say whether the person left,
        # was kicked, or was removed by a prune. Never attribute an unrelated
        # recent prune audit entry to this member's departure.

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User):
        async def restore_ban():
            await guild.ban(user, reason="Antinuke: revert unapproved unban")

        await self._handle(
            guild,
            filter_name="member_unban",
            action=discord.AuditLogAction.unban,
            target_id=user.id,
            event_name="Member unbanned",
            target_label=f"{user} (`{user.id}`)",
            rollback=restore_ban,
        )

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if not member.bot:
            return

        async def kick_bot():
            await member.kick(reason="Antinuke: bot added by a non-exempt executor")

        await self._handle(
            member.guild,
            filter_name="bot_add",
            action=discord.AuditLogAction.bot_add,
            target_id=member.id,
            event_name="Bot added",
            target_label=f"{member} (`{member.id}`)",
            rollback=kick_bot,
        )

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel):
        await self._handle(
            channel.guild,
            filter_name="channel_create",
            action=discord.AuditLogAction.channel_create,
            target_id=channel.id,
            event_name="Channel created",
            target_label=f"{channel.name} (`{channel.id}`)",
            rollback=lambda: self._delete_channel(channel),
        )

    @commands.Cog.listener()
    async def on_invite_create(self, invite: discord.Invite):
        guild = invite.guild
        if guild is None:
            return

        async def delete_invite():
            await invite.delete(reason="Antinuke: invite created by a non-exempt executor")

        await self._handle(
            guild,
            filter_name="invite_create",
            action=discord.AuditLogAction.invite_create,
            target_id=invite.code,
            event_name="Invite created",
            target_label=f"Invite `{invite.code}` in {getattr(invite.channel, 'name', 'unknown channel')}",
            rollback=delete_invite,
        )

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel):
        await self._handle(
            channel.guild,
            filter_name="channel_delete",
            action=discord.AuditLogAction.channel_delete,
            target_id=channel.id,
            event_name="Channel deleted",
            target_label=f"{channel.name} (`{channel.id}`)",
            rollback=lambda: self._restore_deleted_channel(channel),
        )

    @commands.Cog.listener()
    async def on_guild_channel_update(
        self,
        before: discord.abc.GuildChannel,
        after: discord.abc.GuildChannel,
    ):
        await self._handle(
            after.guild,
            filter_name="channel_update",
            action=discord.AuditLogAction.channel_update,
            target_id=after.id,
            event_name="Channel updated",
            target_label=f"{after.name} (`{after.id}`)",
            rollback=lambda: self._restore_channel(before, after),
        )

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role):
        await self._handle(
            role.guild,
            filter_name="role_create",
            action=discord.AuditLogAction.role_create,
            target_id=role.id,
            event_name="Role created",
            target_label=f"{role.name} (`{role.id}`)",
            rollback=lambda: self._delete_role(role),
        )

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        await self._handle(
            role.guild,
            filter_name="role_delete",
            action=discord.AuditLogAction.role_delete,
            target_id=role.id,
            event_name="Role deleted",
            target_label=f"{role.name} (`{role.id}`)",
            rollback=lambda: self._restore_deleted_role(role),
        )

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role):
        await self._handle(
            after.guild,
            filter_name="role_update",
            action=discord.AuditLogAction.role_update,
            target_id=after.id,
            event_name="Role updated",
            target_label=f"{after.name} (`{after.id}`)",
            rollback=lambda: self._restore_role(before, after),
        )

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        old_role_ids = {role.id for role in before.roles}
        added_dangerous_roles = [
            role
            for role in after.roles
            if role.id not in old_role_ids
            and role.permissions.value & _DANGEROUS_PERMISSIONS
        ]
        if not added_dangerous_roles:
            return

        async def remove_added_roles():
            await after.remove_roles(
                *added_dangerous_roles,
                reason="Antinuke: remove unapproved dangerous roles",
            )

        await self._handle(
            after.guild,
            filter_name="member_role_update",
            action=discord.AuditLogAction.member_role_update,
            target_id=after.id,
            event_name="Dangerous role granted",
            target_label=f"{after} (`{after.id}`)",
            rollback=remove_added_roles,
        )

    @commands.Cog.listener()
    async def on_guild_update(self, before: discord.Guild, after: discord.Guild):
        await self._handle(
            after,
            filter_name="guild_update",
            action=discord.AuditLogAction.guild_update,
            target_id=after.id,
            event_name="Server settings changed",
            target_label=after.name,
            rollback=lambda: self._restore_guild_name(before, after),
        )

    @commands.Cog.listener()
    async def on_webhooks_update(self, channel: discord.abc.GuildChannel):
        guild = channel.guild
        settings = await get_settings(guild.id)
        if not settings["enabled"] or not await is_filter_enabled(guild.id, "webhook_update"):
            return

        actions = (
            discord.AuditLogAction.webhook_create,
            discord.AuditLogAction.webhook_update,
            discord.AuditLogAction.webhook_delete,
        )

        # The audit entry's target is the *webhook* id, not the channel id, so
        # match on the channel stored in the entry's changes instead.
        def in_this_channel(entry: discord.AuditLogEntry) -> bool:
            for side in (entry.after, entry.before):
                changed = getattr(side, "channel", None)
                changed_id = getattr(changed, "id", None) or getattr(side, "channel_id", None)
                if changed_id is not None:
                    return int(changed_id) == channel.id
            return True

        found = await asyncio.gather(
            *(
                find_audit_entry(
                    guild,
                    action,
                    None,
                    max_age_seconds=10,
                    exclude_ids=self._seen_ids,
                    predicate=in_this_channel,
                    delays=(0.0, 0.4, 0.9, 1.5),
                )
                for action in actions
            ),
            return_exceptions=True,
        )
        entries = [e for e in found if isinstance(e, discord.AuditLogEntry)]
        if not entries:
            return
        entry = max(entries, key=lambda e: e.id)
        await self._handle(
            guild,
            filter_name="webhook_update",
            action=entry.action,
            target_id=None,
            event_name="Webhook changed",
            target_label=f"{channel.name} (`{channel.id}`)",
            entry=entry,
            whitelist_feature=entry.action.name,
        )

    @commands.Cog.listener()
    async def on_guild_emojis_update(
        self,
        guild: discord.Guild,
        before: list[discord.Emoji],
        after: list[discord.Emoji],
    ):
        old = {emoji.id: emoji for emoji in before}
        new = {emoji.id: emoji for emoji in after}
        for emoji_id in new.keys() - old.keys():
            emoji = new[emoji_id]
            await self._handle(
                guild,
                filter_name="emoji_create",
                action=discord.AuditLogAction.emoji_create,
                target_id=emoji_id,
                event_name="Emoji created",
                target_label=f":{emoji.name}: (`{emoji.id}`)",
                rollback=lambda emoji=emoji: emoji.delete(
                    reason="Antinuke: remove unapproved emoji"
                ),
            )
        for emoji_id in old.keys() - new.keys():
            emoji = old[emoji_id]
            await self._handle(
                guild,
                filter_name="emoji_delete",
                action=discord.AuditLogAction.emoji_delete,
                target_id=emoji_id,
                event_name="Emoji deleted",
                target_label=f":{emoji.name}: (`{emoji.id}`)",
                rollback=lambda emoji=emoji: self._restore_deleted_emoji(guild, emoji),
            )
        for emoji_id in old.keys() & new.keys():
            old_emoji, new_emoji = old[emoji_id], new[emoji_id]
            if (old_emoji.name, old_emoji.roles) == (new_emoji.name, new_emoji.roles):
                continue
            await self._handle(
                guild,
                filter_name="emoji_update",
                action=discord.AuditLogAction.emoji_update,
                target_id=emoji_id,
                event_name="Emoji updated",
                target_label=f":{new_emoji.name}: (`{emoji_id}`)",
                rollback=lambda emoji=old_emoji: emoji.edit(
                    name=emoji.name,
                    roles=emoji.roles,
                    reason="Antinuke: revert unapproved emoji update",
                ),
            )

    @commands.Cog.listener()
    async def on_guild_stickers_update(
        self,
        guild: discord.Guild,
        before: list[discord.GuildSticker],
        after: list[discord.GuildSticker],
    ):
        old = {sticker.id: sticker for sticker in before}
        new = {sticker.id: sticker for sticker in after}
        for sticker_id in new.keys() - old.keys():
            sticker = new[sticker_id]
            await self._handle(
                guild,
                filter_name="sticker_create",
                action=discord.AuditLogAction.sticker_create,
                target_id=sticker_id,
                event_name="Sticker created",
                target_label=f"{sticker.name} (`{sticker.id}`)",
                rollback=lambda sticker=sticker: sticker.delete(
                    reason="Antinuke: remove unapproved sticker"
                ),
            )
        for sticker_id in old.keys() - new.keys():
            sticker = old[sticker_id]
            await self._handle(
                guild,
                filter_name="sticker_delete",
                action=discord.AuditLogAction.sticker_delete,
                target_id=sticker_id,
                event_name="Sticker deleted",
                target_label=f"{sticker.name} (`{sticker.id}`)",
                rollback=lambda sticker=sticker: self._restore_deleted_sticker(
                    guild, sticker
                ),
            )
        for sticker_id in old.keys() & new.keys():
            old_sticker, new_sticker = old[sticker_id], new[sticker_id]
            old_state = (
                old_sticker.name,
                old_sticker.description,
                old_sticker.emoji,
            )
            new_state = (
                new_sticker.name,
                new_sticker.description,
                new_sticker.emoji,
            )
            if old_state == new_state:
                continue
            await self._handle(
                guild,
                filter_name="sticker_update",
                action=discord.AuditLogAction.sticker_update,
                target_id=sticker_id,
                event_name="Sticker updated",
                target_label=f"{new_sticker.name} (`{sticker_id}`)",
                rollback=lambda sticker=old_sticker: sticker.edit(
                    name=sticker.name,
                    description=sticker.description,
                    emoji=sticker.emoji,
                    reason="Antinuke: revert unapproved sticker update",
                ),
            )

    @commands.Cog.listener()
    async def on_ready(self):
        for guild in self.bot.guilds:
            settings = await get_settings(guild.id)
            if settings["enabled"] and await is_filter_enabled(
                guild.id, "integration_update"
            ):
                await self._cache_integrations(guild)

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        settings = await get_settings(guild.id)
        if settings["enabled"] and await is_filter_enabled(
            guild.id, "integration_update"
        ):
            await self._cache_integrations(guild)

    @commands.Cog.listener()
    async def on_guild_integrations_update(self, guild: discord.Guild):
        previous = self._integration_snapshots.get(guild.id)
        try:
            current = await self._integration_snapshot(guild)
        except (discord.Forbidden, discord.HTTPException, AttributeError):
            return
        self._integration_snapshots[guild.id] = current
        if previous is None:
            return

        old_ids, new_ids = set(previous), set(current)
        changes = [
            (
                integration_id,
                discord.AuditLogAction.integration_create,
                "Integration created",
            )
            for integration_id in new_ids - old_ids
        ]
        changes.extend(
            (
                integration_id,
                discord.AuditLogAction.integration_delete,
                "Integration deleted",
            )
            for integration_id in old_ids - new_ids
        )
        changes.extend(
            (
                integration_id,
                discord.AuditLogAction.integration_update,
                "Integration updated",
            )
            for integration_id in old_ids & new_ids
            if previous[integration_id] != current[integration_id]
        )
        for integration_id, action, event_name in changes:
            await self._handle(
                guild,
                filter_name="integration_update",
                action=action,
                target_id=integration_id,
                event_name=event_name,
                target_label=f"Integration (`{integration_id}`)",
            )

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.guild is None or message.author is None:
            return

        if message.mention_everyone:
            await self._handle_direct(
                message.guild,
                message.author,
                filter_name="mention_everyone",
                event_name="@everyone / @here mention",
                target_label=f"#{getattr(message.channel, 'name', 'channel')}",
                rollback=lambda: message.delete(
                    reason="Antinuke: unapproved mass mention"
                ),
            )
            return

        if message.role_mentions:
            names = ", ".join(f"@{role.name}" for role in message.role_mentions[:5])
            await self._handle_direct(
                message.guild,
                message.author,
                filter_name="role_ping",
                event_name="Role mention",
                target_label=f"#{getattr(message.channel, 'name', 'channel')}: {names}",
                rollback=lambda: message.delete(
                    reason="Antinuke: unapproved role mention"
                ),
            )


async def setup(bot: commands.Bot):
    await init_db()
    await bot.add_cog(AntinukeModules(bot))

