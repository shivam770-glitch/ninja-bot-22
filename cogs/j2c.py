"""Join to Create (J2C) - temporary voice channels with a button control panel.

Flow
----
* ``j2c setup``  creates a category, a "Join to Create" hub voice channel and a
  ``voice-interface`` text channel that holds the control panel.
* Joining the hub makes the bot create a private-ish voice channel owned by that
  member and move them into it.  The channel is deleted when it becomes empty.
* The panel buttons (Rename, Limit, Lock, Waiting Room, Trust, Untrust, Invite,
  Kick, Ban, Unban, Claim, Transfer, Delete) control the channel the clicker is in.

Panel buttons are persistent: they are handled in ``on_interaction`` by custom_id
(``j2c:<action>``), so they keep working after a bot restart.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

import aiosqlite
import discord
from discord import ui
from discord.ext import commands

from utils.config import FOOTER_CREDIT
from XEON.emojis import E, partial

LOGGER = logging.getLogger(__name__)

DB_PATH = Path("db/j2c.db")
ACCENT = discord.Colour(0x000000)
MAX_HUBS_PER_GUILD = 3
CREATE_COOLDOWN = 3.0  # seconds between temp-channel creations per member

# (action, label, emoji key, style, description shown on the panel)
_S = discord.ButtonStyle
BUTTONS: list[tuple[str, str, str, discord.ButtonStyle, str]] = [
    ("rename",   "Rename",       "VC_RENAME",   _S.secondary, "Change your voice channel's name"),
    ("limit",    "Limit",        "VC_LIMIT",    _S.secondary, "Set user capacity limit (0-99)"),
    ("lock",     "Lock",         "VC_LOCK",     _S.secondary, "Toggle channel lock/unlock for everyone"),
    ("waiting",  "Waiting Room", "VC_WAIT",     _S.secondary, "Toggle permission to speak"),
    ("trust",    "Trust",        "VC_TRUST",    _S.secondary, "Allow a user to bypass lock, limit & waiting room"),
    ("untrust",  "Untrust",      "VC_UNTRUST",  _S.secondary, "Revoke a user's bypass"),
    ("invite",   "Invite",       "VC_INVITE",   _S.secondary, "Send a direct invitation to a user"),
    ("kick",     "Kick",         "VC_KICK",     _S.secondary, "Disconnect a member from your VC"),
    ("ban",      "Ban",          "VC_BAN",      _S.danger,    "Block a user from joining"),
    ("unban",    "Unban",        "VC_UNBAN",    _S.success,   "Unblock a user"),
    ("claim",    "Claim",        "VC_CLAIM",    _S.primary,   "Take over the VC if the owner left"),
    ("transfer", "Transfer",     "VC_TRANSFER", _S.secondary, "Give VC ownership to someone else"),
    ("delete",   "Delete",       "VC_DELETE",   _S.danger,    "Instantly destroy your temporary VC"),
]
ROWS = ((0, 4), (4, 8), (8, 13))  # button slices per ActionRow
ACTION_NAMES = {b[0] for b in BUTTONS}


# ───────────────────────────── storage ─────────────────────────────
async def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.executescript(
            """
            CREATE TABLE IF NOT EXISTS j2c_hubs (
                hub_id           INTEGER PRIMARY KEY,
                guild_id         INTEGER NOT NULL,
                category_id      INTEGER,
                panel_channel_id INTEGER,
                panel_message_id INTEGER
            );
            CREATE TABLE IF NOT EXISTS j2c_temps (
                channel_id INTEGER PRIMARY KEY,
                guild_id   INTEGER NOT NULL,
                owner_id   INTEGER NOT NULL,
                hub_id     INTEGER NOT NULL
            );
            """
        )
        await db.commit()


async def _fetch(query: str, params: tuple = ()) -> list[dict]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(query, params) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def _exec(query: str, params: tuple = ()) -> int:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cur = await db.execute(query, params)
        await db.commit()
        return cur.rowcount


async def get_hub(hub_id: int) -> dict | None:
    rows = await _fetch("SELECT * FROM j2c_hubs WHERE hub_id=?", (hub_id,))
    return rows[0] if rows else None


async def get_hubs(guild_id: int) -> list[dict]:
    return await _fetch("SELECT * FROM j2c_hubs WHERE guild_id=? ORDER BY hub_id", (guild_id,))


async def get_temp(channel_id: int) -> dict | None:
    rows = await _fetch("SELECT * FROM j2c_temps WHERE channel_id=?", (channel_id,))
    return rows[0] if rows else None


async def get_temps(guild_id: int | None = None) -> list[dict]:
    if guild_id is None:
        return await _fetch("SELECT * FROM j2c_temps")
    return await _fetch("SELECT * FROM j2c_temps WHERE guild_id=?", (guild_id,))


# ───────────────────────────── UI builders ─────────────────────────────
def _view(*lines: str, title: str | None = None) -> ui.LayoutView:
    view = ui.LayoutView(timeout=None)
    container = ui.Container(accent_color=ACCENT)
    if title:
        container.add_item(ui.TextDisplay(f"### {title}"))
        container.add_item(ui.Separator())
    for line in lines:
        container.add_item(ui.TextDisplay(line))
    view.add_item(container)
    return view


def _err(text: str) -> ui.LayoutView:
    return _view(f"{E['ERROR']} {text}")


def build_panel() -> ui.LayoutView:
    """The persistent TempVoice control panel (buttons are handled by custom_id)."""
    view = ui.LayoutView(timeout=None)
    container = ui.Container(accent_color=ACCENT)
    container.add_item(ui.TextDisplay(
        f"## {E['J2C']} TempVoice Interface\n"
        "Use the buttons below to control and manage your temporary voice channel in real-time."
    ))
    container.add_item(ui.Separator(visible=False))
    container.add_item(ui.TextDisplay("\n".join(
        f"> {E[key]} **{label}:** {desc}" for _, label, key, _, desc in BUTTONS
    )))
    container.add_item(ui.TextDisplay("*Click any button below to manage your channel:*"))
    container.add_item(ui.Separator())
    for start, end in ROWS:
        row = ui.ActionRow()
        for action, label, key, style, _ in BUTTONS[start:end]:
            row.add_item(ui.Button(
                label=label, emoji=partial(key), style=style, custom_id=f"j2c:{action}",
            ))
        container.add_item(row)
    container.add_item(ui.Separator())
    container.add_item(ui.TextDisplay(f"-# {FOOTER_CREDIT}"))
    view.add_item(container)
    return view


async def _say(interaction: discord.Interaction, text: str, ok: bool = True) -> None:
    content = f"{E['SUCCESS'] if ok else E['ERROR']} {text}"
    try:
        if interaction.response.is_done():
            await interaction.followup.send(content, ephemeral=True)
        else:
            await interaction.response.send_message(content, ephemeral=True)
    except discord.HTTPException:
        pass


def _owner_overwrite() -> discord.PermissionOverwrite:
    return discord.PermissionOverwrite(
        view_channel=True, connect=True, speak=True, stream=True, move_members=True,
    )


# ───────────────────────────── modals ─────────────────────────────
class RenameModal(ui.Modal, title="Rename your voice channel"):
    new_name = ui.TextInput(label="New channel name", min_length=1, max_length=100)

    def __init__(self, cog: "J2C", channel: discord.VoiceChannel):
        super().__init__()
        self.cog = cog
        self.channel_id = channel.id
        self.new_name.default = channel.name

    async def on_submit(self, interaction: discord.Interaction) -> None:
        channel = await self.cog.owned_channel(interaction, self.channel_id)
        if channel is None:
            return
        try:
            await channel.edit(name=self.new_name.value.strip()[:100], reason="J2C rename")
        except discord.HTTPException as err:
            return await _say(interaction, f"Couldn't rename the channel ({err.status}). "
                                           "Discord limits renames to 2 per 10 minutes.", False)
        await _say(interaction, f"Channel renamed to **{channel.name}**.")


class LimitModal(ui.Modal, title="Set user limit"):
    limit = ui.TextInput(label="User limit (0 = unlimited, max 99)", min_length=1, max_length=2)

    def __init__(self, cog: "J2C", channel: discord.VoiceChannel):
        super().__init__()
        self.cog = cog
        self.channel_id = channel.id
        self.limit.default = str(channel.user_limit)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        channel = await self.cog.owned_channel(interaction, self.channel_id)
        if channel is None:
            return
        raw = self.limit.value.strip()
        if not raw.isdigit() or not 0 <= int(raw) <= 99:
            return await _say(interaction, "Enter a number from 0 to 99.", False)
        value = int(raw)
        try:
            await channel.edit(user_limit=value, reason="J2C limit")
        except discord.HTTPException:
            return await _say(interaction, "Couldn't change the limit.", False)
        await _say(interaction, "User limit removed." if value == 0 else f"User limit set to **{value}**.")


# ───────────────────────────── user picker ─────────────────────────────
class PickView(ui.View):
    """Ephemeral user-select used by Trust / Untrust / Invite / Kick / Ban / Unban / Transfer."""

    def __init__(self, cog: "J2C", owner_id: int, channel_id: int, action: str, placeholder: str):
        super().__init__(timeout=60)
        self.cog = cog
        self.owner_id = owner_id
        self.channel_id = channel_id
        self.action = action
        self.select = ui.UserSelect(placeholder=placeholder, min_values=1, max_values=1)
        self.select.callback = self._picked
        self.add_item(self.select)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.owner_id

    async def _picked(self, interaction: discord.Interaction) -> None:
        channel = await self.cog.owned_channel(interaction, self.channel_id)
        if channel is None:
            return
        target = self.select.values[0]
        ok, text = await self.cog.target_action(self.action, channel, interaction.user, target)
        try:
            await interaction.response.edit_message(
                content=f"{E['SUCCESS'] if ok else E['ERROR']} {text}", view=None,
            )
        except discord.HTTPException:
            pass
        self.stop()


PICK_PLACEHOLDERS = {
    "trust": "Select a user to trust",
    "untrust": "Select a user to untrust",
    "invite": "Select a user to invite",
    "kick": "Select a user to kick",
    "ban": "Select a user to ban",
    "unban": "Select a user to unban",
    "transfer": "Select the new owner",
}


# ───────────────────────────── cog ─────────────────────────────
class J2C(commands.Cog):
    """Join-to-Create temporary voice channels."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._cooldown: dict[tuple[int, int], float] = {}

    async def cog_load(self) -> None:
        await init_db()

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        """Drop temp-channel records whose channel is gone and delete empty leftovers."""
        for row in await get_temps():
            channel = self.bot.get_channel(row["channel_id"])
            if channel is None:
                await _exec("DELETE FROM j2c_temps WHERE channel_id=?", (row["channel_id"],))
            elif isinstance(channel, discord.VoiceChannel) and not channel.members:
                await self._delete_temp(channel, "J2C cleanup after restart")

    # ── helpers ──
    async def _delete_temp(self, channel: discord.VoiceChannel, reason: str) -> None:
        await _exec("DELETE FROM j2c_temps WHERE channel_id=?", (channel.id,))
        try:
            await channel.delete(reason=reason)
        except discord.HTTPException:
            pass

    async def owned_channel(
        self, interaction: discord.Interaction, channel_id: int
    ) -> discord.VoiceChannel | None:
        """Re-validate (after a modal/picker) that the user still owns the temp channel."""
        row = await get_temp(channel_id)
        channel = interaction.guild.get_channel(channel_id) if interaction.guild else None
        if row is None or not isinstance(channel, discord.VoiceChannel):
            await _say(interaction, "That voice channel no longer exists.", False)
            return None
        if row["owner_id"] != interaction.user.id:
            await _say(interaction, "You are no longer the owner of that channel.", False)
            return None
        return channel

    async def _context(
        self, interaction: discord.Interaction, *, owner_only: bool = True
    ) -> tuple[discord.VoiceChannel, dict] | None:
        voice = getattr(interaction.user, "voice", None)
        channel = voice.channel if voice else None
        if channel is None:
            await _say(interaction, "Join your temporary voice channel first.", False)
            return None
        row = await get_temp(channel.id)
        if row is None:
            await _say(interaction, "You're not in a temporary voice channel.", False)
            return None
        if owner_only and row["owner_id"] != interaction.user.id:
            await _say(interaction, "Only the channel owner can do that. "
                                    "If the owner left, press **Claim**.", False)
            return None
        return channel, row

    async def _set_owner(
        self, channel: discord.VoiceChannel, old_id: int, new_member: discord.Member
    ) -> None:
        await _exec("UPDATE j2c_temps SET owner_id=? WHERE channel_id=?", (new_member.id, channel.id))
        old_member = channel.guild.get_member(old_id)
        if old_member is not None and old_member.id != new_member.id:
            # previous owner stays allowed in, but loses owner extras
            await channel.set_permissions(
                old_member,
                overwrite=discord.PermissionOverwrite(view_channel=True, connect=True, speak=True),
                reason="J2C ownership change",
            )
        await channel.set_permissions(new_member, overwrite=_owner_overwrite(), reason="J2C new owner")

    # ── panel button dispatch ──
    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component or interaction.guild is None:
            return
        cid = (interaction.data or {}).get("custom_id", "")
        if not cid.startswith("j2c:"):
            return
        action = cid.split(":", 1)[1]
        if action not in ACTION_NAMES:
            return
        try:
            await self._handle_button(interaction, action)
        except discord.Forbidden:
            await _say(interaction, "I'm missing permissions to do that. "
                                    "Give me Manage Channels, Manage Roles and Move Members.", False)
        except Exception:
            LOGGER.exception("[J2C] button %s failed", action)
            await _say(interaction, "Something went wrong. Please try again.", False)

    async def _handle_button(self, interaction: discord.Interaction, action: str) -> None:
        if action == "claim":
            return await self._claim(interaction)
        ctx = await self._context(interaction)
        if ctx is None:
            return
        channel, row = ctx
        guild = interaction.guild
        everyone = guild.default_role

        if action == "rename":
            return await interaction.response.send_modal(RenameModal(self, channel))
        if action == "limit":
            return await interaction.response.send_modal(LimitModal(self, channel))

        if action == "lock":
            ow = channel.overwrites_for(everyone)
            locked = ow.connect is False
            ow.connect = None if locked else False
            await channel.set_permissions(everyone, overwrite=ow, reason="J2C lock toggle")
            return await _say(interaction, "Channel **unlocked** for everyone." if locked
                              else "Channel **locked**. Only trusted members can join.")

        if action == "waiting":
            ow = channel.overwrites_for(everyone)
            enabled = ow.speak is False
            ow.speak = None if enabled else False
            await channel.set_permissions(everyone, overwrite=ow, reason="J2C waiting room toggle")
            return await _say(interaction, "Waiting room **disabled**. Everyone can speak." if enabled
                              else "Waiting room **enabled**. Only trusted members can speak.")

        if action == "delete":
            await _say(interaction, "Deleting your voice channel...")
            return await self._delete_temp(channel, f"J2C deleted by {interaction.user}")

        if action in PICK_PLACEHOLDERS:
            view = PickView(self, interaction.user.id, channel.id, action, PICK_PLACEHOLDERS[action])
            return await interaction.response.send_message(
                f"{E['VC_' + action.upper()]} Choose a member:", view=view, ephemeral=True,
            )

    async def _claim(self, interaction: discord.Interaction) -> None:
        ctx = await self._context(interaction, owner_only=False)
        if ctx is None:
            return
        channel, row = ctx
        member = interaction.user
        if row["owner_id"] == member.id:
            return await _say(interaction, "You already own this channel.", False)
        owner = interaction.guild.get_member(row["owner_id"])
        if owner is not None and owner in channel.members:
            return await _say(interaction, f"{owner.mention} is still in the channel.", False)
        await self._set_owner(channel, row["owner_id"], member)
        await _say(interaction, f"You are now the owner of {channel.mention}.")

    # ── actions that need a target member ──
    async def target_action(
        self,
        action: str,
        channel: discord.VoiceChannel,
        owner: discord.Member,
        target: discord.abc.User,
    ) -> tuple[bool, str]:
        guild = channel.guild
        member = target if isinstance(target, discord.Member) else guild.get_member(target.id)
        if target.id == owner.id:
            return False, "You can't use that on yourself."
        if target.bot and action in {"invite", "transfer", "trust"}:
            return False, "That doesn't work on bots."
        ref = member or discord.Object(id=target.id)
        label = member.mention if member else f"<@{target.id}>"
        try:
            if action == "trust":
                ow = channel.overwrites_for(ref)
                ow.view_channel = ow.connect = ow.speak = True
                await channel.set_permissions(ref, overwrite=ow, reason="J2C trust")
                return True, f"{label} is now trusted: they can join and speak freely."

            if action == "untrust":
                ow = channel.overwrites_for(ref)
                if ow.connect is not True:
                    return False, f"{label} isn't trusted."
                ow.view_channel = ow.connect = ow.speak = None
                await channel.set_permissions(ref, overwrite=None if ow.is_empty() else ow,
                                              reason="J2C untrust")
                return True, f"{label} is no longer trusted."

            if action == "invite":
                ow = channel.overwrites_for(ref)
                ow.view_channel = ow.connect = True
                await channel.set_permissions(ref, overwrite=ow, reason="J2C invite")
                invite = await channel.create_invite(max_age=3600, max_uses=1, unique=True,
                                                     reason="J2C invite")
                try:
                    await target.send(f"{owner.display_name} invited you to join **{channel.name}** "
                                      f"in **{guild.name}**:\n{invite.url}")
                except (discord.Forbidden, discord.HTTPException):
                    return True, f"Couldn't DM {label}, but they can now join {channel.mention}."
                return True, f"Invitation sent to {label}."

            if action == "kick":
                if member is None or member not in channel.members:
                    return False, f"{label} isn't in your voice channel."
                await member.move_to(None, reason="J2C kick")
                return True, f"{label} was disconnected."

            if action == "ban":
                ow = channel.overwrites_for(ref)
                ow.connect = False
                await channel.set_permissions(ref, overwrite=ow, reason="J2C ban")
                if member is not None and member in channel.members:
                    await member.move_to(None, reason="J2C ban")
                return True, f"{label} is banned from this channel."

            if action == "unban":
                ow = channel.overwrites_for(ref)
                if ow.connect is not False:
                    return False, f"{label} isn't banned."
                ow.connect = None
                await channel.set_permissions(ref, overwrite=None if ow.is_empty() else ow,
                                              reason="J2C unban")
                return True, f"{label} can join again."

            if action == "transfer":
                if member is None or member not in channel.members:
                    return False, "The new owner must be in your voice channel."
                await self._set_owner(channel, owner.id, member)
                return True, f"Ownership transferred to {member.mention}."
        except discord.Forbidden:
            return False, "I'm missing permissions to do that."
        except discord.HTTPException:
            return False, "Discord rejected that request."
        return False, "Unknown action."

    # ── temp channel lifecycle ──
    @commands.Cog.listener()
    async def on_voice_state_update(
        self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ) -> None:
        if after.channel is not None and after.channel != before.channel and not member.bot:
            hub = await get_hub(after.channel.id)
            if hub is not None:
                await self._create_temp(member, after.channel, hub)
        if before.channel is not None and before.channel != after.channel:
            if not before.channel.members and await get_temp(before.channel.id):
                if isinstance(before.channel, discord.VoiceChannel):
                    await self._delete_temp(before.channel, "J2C channel empty")

    async def _create_temp(self, member: discord.Member, hub_channel: discord.VoiceChannel, hub: dict):
        key = (member.guild.id, member.id)
        now = time.monotonic()
        if now - self._cooldown.get(key, 0.0) < CREATE_COOLDOWN:
            return
        self._cooldown[key] = now
        guild = member.guild
        try:
            channel = await guild.create_voice_channel(
                name=f"{member.display_name}'s VC"[:100],
                category=hub_channel.category,
                bitrate=min(hub_channel.bitrate, int(guild.bitrate_limit)),
                user_limit=hub_channel.user_limit,
                reason=f"J2C channel for {member}",
            )
            await channel.set_permissions(member, overwrite=_owner_overwrite(), reason="J2C owner")
            await _exec(
                "INSERT OR REPLACE INTO j2c_temps (channel_id, guild_id, owner_id, hub_id) VALUES (?,?,?,?)",
                (channel.id, guild.id, member.id, hub_channel.id),
            )
            await member.move_to(channel, reason="J2C")
        except discord.Forbidden:
            LOGGER.warning("[J2C] missing permissions in guild %s", guild.id)
        except discord.HTTPException as err:
            LOGGER.warning("[J2C] could not create channel in %s: %s", guild.id, err)
            # member left the hub before the move -> remove the unused channel
            row = await _fetch("SELECT channel_id FROM j2c_temps WHERE owner_id=? AND guild_id=?",
                               (member.id, guild.id))
            for r in row:
                ch = guild.get_channel(r["channel_id"])
                if isinstance(ch, discord.VoiceChannel) and not ch.members:
                    await self._delete_temp(ch, "J2C owner left before move")

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        await _exec("DELETE FROM j2c_temps WHERE channel_id=?", (channel.id,))
        await _exec("DELETE FROM j2c_hubs WHERE hub_id=?", (channel.id,))

    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild) -> None:
        await _exec("DELETE FROM j2c_temps WHERE guild_id=?", (guild.id,))
        await _exec("DELETE FROM j2c_hubs WHERE guild_id=?", (guild.id,))

    # ── commands ──
    @commands.hybrid_group(
        name="j2c",
        aliases=["join2create", "jtc"],
        invoke_without_command=True,
        description="Join to Create temporary voice channels",
    )
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def j2c(self, ctx: commands.Context):
        try:
            from utils.category_help import send_category_help
            if await send_category_help(ctx, "j2c", self.bot):
                return
        except Exception:
            pass
        p = ctx.prefix
        await ctx.send(view=_view(
            f"`{p}j2c setup` — configure a new Join to Create voice hub\n"
            f"`{p}j2c panel` — post the interactive voice control interface\n"
            f"`{p}j2c config` — view current setup channels\n"
            f"`{p}j2c reset` — reset and delete Join to Create settings",
            title=f"{E['J2C']} Join to Create Commands",
        ))

    @j2c.command(name="setup", description="Configure a new Join to Create voice hub")
    @commands.has_permissions(manage_guild=True)
    async def setup_cmd(self, ctx: commands.Context):
        guild = ctx.guild
        me = guild.me
        missing = [name for attr, name in (
            ("manage_channels", "Manage Channels"), ("manage_roles", "Manage Roles"),
            ("move_members", "Move Members"), ("view_channel", "View Channels"),
            ("create_instant_invite", "Create Invite"),
        ) if not getattr(me.guild_permissions, attr, False)]
        if missing:
            return await ctx.send(view=_err("I need these permissions first: " + ", ".join(missing)))
        if len(await get_hubs(guild.id)) >= MAX_HUBS_PER_GUILD:
            return await ctx.send(view=_err(
                f"You can have up to {MAX_HUBS_PER_GUILD} Join to Create hubs. "
                f"Use `{ctx.prefix}j2c reset` to start over."))
        async with ctx.typing():
            try:
                category = await guild.create_category("Join to Create", reason="J2C setup")
                hub = await guild.create_voice_channel(
                    "➕ Join to Create", category=category, reason="J2C setup")
                text = await guild.create_text_channel(
                    "voice-interface", category=category, reason="J2C setup",
                    overwrites={
                        guild.default_role: discord.PermissionOverwrite(
                            view_channel=True, send_messages=False, add_reactions=False),
                        me: discord.PermissionOverwrite(
                            view_channel=True, send_messages=True, embed_links=True),
                    },
                    topic="Control your temporary voice channel with the buttons below.",
                )
                message = await text.send(view=build_panel())
            except discord.Forbidden:
                return await ctx.send(view=_err("I don't have permission to create those channels."))
            except discord.HTTPException as err:
                return await ctx.send(view=_err(f"Discord rejected the setup ({err.status})."))
            await _exec(
                "INSERT OR REPLACE INTO j2c_hubs (hub_id, guild_id, category_id, panel_channel_id, "
                "panel_message_id) VALUES (?,?,?,?,?)",
                (hub.id, guild.id, category.id, text.id, message.id),
            )
        await ctx.send(view=_view(
            f"**Hub:** {hub.mention}\n**Interface:** {text.mention}\n**Category:** {category.mention}",
            "-# Join the hub to get your own voice channel. Rename the hub or move it as you like.",
            title=f"{E['SUCCESS']} Join to Create is ready",
        ))

    @j2c.command(name="panel", description="Post the interactive voice control interface")
    @commands.has_permissions(manage_guild=True)
    async def panel_cmd(self, ctx: commands.Context, channel: discord.TextChannel | None = None):
        channel = channel or ctx.channel
        if not isinstance(channel, discord.TextChannel):
            return await ctx.send(view=_err("Choose a text channel."))
        perms = channel.permissions_for(ctx.guild.me)
        if not (perms.view_channel and perms.send_messages):
            return await ctx.send(view=_err(f"I can't send messages in {channel.mention}."))
        await channel.send(view=build_panel())
        if channel.id != ctx.channel.id:
            await ctx.send(view=_view(f"Panel posted in {channel.mention}.", title=f"{E['SUCCESS']} Done"))
        elif ctx.interaction is not None:
            await ctx.send(f"{E['SUCCESS']} Panel posted.", ephemeral=True)

    @j2c.command(name="config", aliases=["settings"], description="View current setup channels")
    @commands.has_permissions(manage_guild=True)
    async def config_cmd(self, ctx: commands.Context):
        hubs = await get_hubs(ctx.guild.id)
        if not hubs:
            return await ctx.send(view=_err(
                f"Join to Create isn't set up. Run `{ctx.prefix}j2c setup`."))
        temps = await get_temps(ctx.guild.id)
        blocks = []
        for i, h in enumerate(hubs, 1):
            active = sum(1 for t in temps if t["hub_id"] == h["hub_id"])
            category = f"<#{h['category_id']}>" if h["category_id"] else "None"
            interface = f"<#{h['panel_channel_id']}>" if h["panel_channel_id"] else "None"
            blocks.append(
                f"**#{i}** — Hub: <#{h['hub_id']}>\n"
                f"{E['DOT']} Category: {category}\n"
                f"{E['DOT']} Interface: {interface}\n"
                f"{E['DOT']} Active temp channels: `{active}`"
            )
        await ctx.send(view=_view("\n\n".join(blocks), title=f"{E['J2C']} Join to Create Config"))

    @j2c.command(name="reset", description="Reset and delete Join to Create settings")
    @commands.has_permissions(manage_guild=True)
    async def reset_cmd(self, ctx: commands.Context):
        hubs = await get_hubs(ctx.guild.id)
        if not hubs:
            return await ctx.send(view=_err("Join to Create isn't set up in this server."))
        from utils.ui import confirmation_prompt
        if not await confirmation_prompt(ctx, self.bot.user):
            return
        guild = ctx.guild
        removed_vcs = 0
        for t in await get_temps(guild.id):
            ch = guild.get_channel(t["channel_id"])
            if isinstance(ch, discord.VoiceChannel):
                await self._delete_temp(ch, "J2C reset")
                removed_vcs += 1
        for h in hubs:
            hub_ch = guild.get_channel(h["hub_id"])
            if hub_ch is not None:
                try:
                    await hub_ch.delete(reason="J2C reset")
                except discord.HTTPException:
                    pass
            panel_ch = guild.get_channel(h["panel_channel_id"] or 0)
            if isinstance(panel_ch, discord.TextChannel) and h["panel_message_id"]:
                try:
                    await (await panel_ch.fetch_message(h["panel_message_id"])).delete()
                except discord.HTTPException:
                    pass
        await _exec("DELETE FROM j2c_temps WHERE guild_id=?", (guild.id,))
        await _exec("DELETE FROM j2c_hubs WHERE guild_id=?", (guild.id,))
        await ctx.send(view=_view(
            f"Removed **{len(hubs)}** hub(s) and **{removed_vcs}** temporary channel(s).",
            "-# The category and interface text channel were left in place - delete them manually if unwanted.",
            title=f"{E['SUCCESS']} Join to Create Reset",
        ))


async def setup(bot: commands.Bot):
    await bot.add_cog(J2C(bot))
