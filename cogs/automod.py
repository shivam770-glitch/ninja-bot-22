from __future__ import annotations

import re
import time
import sys
from collections import defaultdict, deque
from contextvars import ContextVar
from datetime import timedelta, timezone, datetime
from pathlib import Path
from urllib.parse import urlsplit

import discord
from discord.ext import commands
from utils.config import OWNER_IDS
from utils.automod_events import event_label, timeout_line
from utils.profanity import ProfanityEngine
from discord.ui import (
    LayoutView, Container, Section, TextDisplay, Separator,
    Thumbnail, ActionRow, Button, Select
)
import aiosqlite

sys.path.insert(0, str(Path(__file__).parent.parent))


ACCENT_COLOR = 0x000000

DB_PATH = "db/automod.db"
_SCAN_STATE: ContextVar[dict | None] = ContextVar("automod_scan_state", default=None)


from XEON.emojis import E as _EMGR

_KEY_MAP = {
    "CHECK": "SUCCESS", "CROSS": "ERROR", "ENABLED": "ENABLED",
    "DISABLED": "DISABLED", "GEARS": "LOADING", "INFO": "INFO",
    "SHIELD": "AUTOMOD", "ARROW": "ARROW", "WARN": "WARNING",
    "LOCK": "LOCK", "CONFIG": "ARROW", "BAT": "ARROW",
    "TIMER": "ARROW", "MUTE": "MUTE", "TRASH": "TRASH",
}

def E(key: str) -> str:
    return _EMGR[_KEY_MAP.get(key, key)]


ALL_FILTERS = [
    "Anti Spam",
    "Anti Caps",
    "Anti Link",
    "Anti Invites",
    "Anti Mass Mention",
    "Anti Emoji Spam",
    "Anti NSFW Link",
    "Anti Attachment Spam",
    "Anti Zalgo Spam",
    "Similar Message Spam",
    "Character Limit Spam",
    "New Line Spam",
    "Blacklist Word",
]

FILTER_DESCRIPTIONS = {
    "Anti Spam":            "Detects rapid messages from a user.",
    "Anti Caps":            "Detects messages with excessive capital letters.",
    "Anti Link":            "Detects unauthorized links.",
    "Anti Invites":         "Detects Discord server invites.",
    "Anti Mass Mention":    "Detects messages with too many mentions.",
    "Anti Emoji Spam":      "Detects messages with too many emojis.",
    "Anti NSFW Link":       "Detects NSFW links and keywords.",
    "Anti Attachment Spam": "Detects messages with too many attachments.",
    "Anti Zalgo Spam":      "Detects messages with excessive Zalgo text.",
    "Similar Message Spam": "Detects users sending very similar messages.",
    "Character Limit Spam": "Detects messages that exceed a character limit.",
    "New Line Spam":        "Detects messages with excessive blank lines.",
    "Blacklist Word":       "Detects messages containing blacklisted words.",
}

DEFAULT_HEAT = {
    "Anti Spam":            15,
    "Anti Caps":            0.12,
    "Anti Link":            100,
    "Anti Invites":         100,
    "Anti Mass Mention":    20,
    "Anti Emoji Spam":      12,
    "Anti NSFW Link":       100,
    "Anti Attachment Spam": 20,
    "Anti Zalgo Spam":      1.5,
    "Similar Message Spam": 22,
    "Character Limit Spam": 0.08,
    "New Line Spam":        5,
    "Blacklist Word":       100,
}

RULES_TEXT = {
    "Anti Spam":            "Triggers if more than 5 messages are sent in 10 seconds.\nPunishment: Auto Mute",
    "Anti Caps":            "Triggers if >70% of message is capital letters (min 45 chars).\nPunishment: Auto Mute",
    "Anti Link":            "Triggers if message contains an unauthorized link.\nPunishment: Auto Mute",
    "Anti Invites":         "Triggers if message contains a Discord server invite.\nPunishment: Auto Mute",
    "Anti Mass Mention":    "Triggers if message contains 5+ mentions.\nPunishment: Auto Mute",
    "Anti Emoji Spam":      "Triggers if message contains more than 5 emojis.\nPunishment: Auto Mute",
    "Anti NSFW Link":       "Blocks messages with NSFW keywords.\nPunishment: Delete (fixed)",
    "Anti Attachment Spam": "Triggers if message has too many attachments.\nPunishment: Auto Mute",
    "Anti Zalgo Spam":      "Deletes messages with excessive Zalgo text.\nPunishment: Delete",
    "Similar Message Spam": "Triggers if a user sends near-identical messages.\nPunishment: Auto Mute",
    "Character Limit Spam": "Triggers if message exceeds the character limit.\nPunishment: Auto Mute",
    "New Line Spam":        "Deletes messages with excessive blank lines.\nPunishment: Delete",
    "Blacklist Word":       "Deletes messages with blacklisted words.\nPunishment: Auto Mute",
}

PUNISHMENT_TYPES = ["Auto Mute", "Kick", "Ban", "Delete"]

_MUTE_DURATIONS = {
    "Anti Spam":            12,
    "Anti Caps":            1,
    "Anti Link":            7,
    "Anti Invites":         12,
    "Anti Mass Mention":    3,
    "Anti Emoji Spam":      1,
    "Anti Attachment Spam": 5,
    "Anti Zalgo Spam":      0,
    "Similar Message Spam": 5,
    "Character Limit Spam": 2,
    "New Line Spam":        0,
    "Blacklist Word":       5,
    # built-in badword / scam-link filter (runs automatically with AutoMod)
    "gali":                 10,
    "phishing":             10,
}

FILTERS_ROW1 = ALL_FILTERS[:7]
FILTERS_ROW2 = ALL_FILTERS[7:]


async def init_db():
    Path("db").mkdir(exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript("""
            CREATE TABLE IF NOT EXISTS automod (
                guild_id INTEGER PRIMARY KEY,
                enabled  INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS automod_filters (
                guild_id   INTEGER,
                filter     TEXT,
                enabled    INTEGER DEFAULT 0,
                punishment TEXT DEFAULT 'Auto Mute',
                heat       REAL DEFAULT 15,
                PRIMARY KEY (guild_id, filter)
            );
            CREATE TABLE IF NOT EXISTS automod_ignored (
                guild_id INTEGER,
                type     TEXT,
                id       INTEGER,
                PRIMARY KEY (guild_id, type, id)
            );
            CREATE TABLE IF NOT EXISTS automod_logging (
                guild_id    INTEGER PRIMARY KEY,
                log_channel INTEGER
            );
            CREATE TABLE IF NOT EXISTS automod_blacklist (
                guild_id INTEGER,
                word     TEXT,
                PRIMARY KEY (guild_id, word)
            );
        """)
        await db.commit()


async def is_enabled(guild_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT enabled FROM automod WHERE guild_id=?", (guild_id,)) as c:
            r = await c.fetchone()
            return r is not None and r[0] == 1


async def get_filter_row(guild_id: int, filter_name: str):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT enabled, punishment, heat FROM automod_filters WHERE guild_id=? AND filter=?",
            (guild_id, filter_name)
        ) as c:
            return await c.fetchone()


async def filter_enabled(guild_id: int, filter_name: str) -> bool:
    row = await get_filter_row(guild_id, filter_name)
    return row is not None and row[0] == 1


async def get_all_filter_data(guild_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT filter, enabled, punishment, heat FROM automod_filters WHERE guild_id=?",
            (guild_id,)
        ) as c:
            rows = await c.fetchall()
    existing = {r[0]: {"enabled": bool(r[1]), "punishment": r[2], "heat": r[3]} for r in rows}
    result = {}
    for f in ALL_FILTERS:
        result[f] = existing.get(f, {
            "enabled": False,
            "punishment": "Auto Mute",
            "heat": DEFAULT_HEAT.get(f, 15),
        })
    return result


async def set_filter(guild_id: int, filter_name: str, enabled: bool = None,
                     punishment: str = None, heat: float = None):
    async with aiosqlite.connect(DB_PATH) as db:
        row = await get_filter_row(guild_id, filter_name)
        if row is None:
            cur_enabled    = bool(enabled) if enabled is not None else False
            cur_punishment = punishment or "Auto Mute"
            cur_heat       = heat if heat is not None else DEFAULT_HEAT.get(filter_name, 15)
        else:
            cur_enabled    = enabled    if enabled is not None    else bool(row[0])
            cur_punishment = punishment if punishment is not None else row[1]
            cur_heat       = heat       if heat is not None       else row[2]

        await db.execute(
            "INSERT OR REPLACE INTO automod_filters (guild_id, filter, enabled, punishment, heat) "
            "VALUES (?,?,?,?,?)",
            (guild_id, filter_name, int(cur_enabled), cur_punishment, cur_heat)
        )
        await db.commit()


async def get_ignored(guild_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT type, id FROM automod_ignored WHERE guild_id=?", (guild_id,)
        ) as c:
            rows = await c.fetchall()
    channels = {r[1] for r in rows if r[0] == "channel"}
    roles    = {r[1] for r in rows if r[0] == "role"}
    return channels, roles


async def get_log_channel(guild_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT log_channel FROM automod_logging WHERE guild_id=?", (guild_id,)
        ) as c:
            r = await c.fetchone()
            return r[0] if r else None


async def get_blacklist(guild_id: int) -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT word FROM automod_blacklist WHERE guild_id=?", (guild_id,)
        ) as c:
            return [r[0] for r in await c.fetchall()]


def _toggle_emoji(state: bool) -> str:
    return E("ENABLED") if state else E("DISABLED")


def _build_filter_text(filter_data: dict) -> str:
    def line(f):
        return f"{E('ARROW')} **{f} :** {_toggle_emoji(filter_data[f]['enabled'])}"
    block1 = "\n".join(line(f) for f in FILTERS_ROW1)
    block2 = "\n".join(line(f) for f in FILTERS_ROW2)
    return f"**Filters [1]:**\n{block1}\n\n**Filters [2]:**\n{block2}"


def _build_settings_text(filter_data: dict) -> str:
    lines = []
    for f in ALL_FILTERS:
        d = filter_data[f]
        pun = d["punishment"]
        status = _toggle_emoji(d["enabled"])
        lines.append(
            f"{E('ARROW')} **{f}** {status}\n"
            f"   └ Punishment: `{pun}`"
        )
    return "\n\n".join(lines)


def build_container(bot, title: str, body: str, footer: str = None,
                    thumbnail_url: str = None) -> Container:
    thumb_url = thumbnail_url or bot.user.display_avatar.url
    section = Section(
        TextDisplay(f"# {title}\n{body}"),
        accessory=Thumbnail(
            media=discord.UnfurledMediaItem(url=thumb_url),
            description="AutoMod"
        )
    )
    components = [section, Separator()]
    if footer:
        components.append(TextDisplay(f"-# {footer}"))
    return Container(*components, accent_color=ACCENT_COLOR)


def build_simple_container(text: str, footer: str = None) -> Container:
    components = [TextDisplay(text)]
    if footer:
        components.append(Separator())
        components.append(TextDisplay(f"-# {footer}"))
    return Container(*components, accent_color=ACCENT_COLOR)


async def is_authorized_user(guild, user_id: int) -> bool:
    """Only the server owner or a server extra owner may use AutoMod."""
    if guild is None:
        return False
    if user_id == guild.owner_id:
        return True
    from utils.antinuke import is_extra_owner
    return await is_extra_owner(guild.id, user_id)


async def is_authorized(ctx) -> bool:
    """AutoMod can only be enabled / configured by the server owner or an extra owner."""
    return await is_authorized_user(ctx.guild, ctx.author.id)


async def interaction_allowed(interaction: discord.Interaction, author_id: int) -> bool:
    """Panel owner check + live re-check that the user is still owner / extra owner."""
    if interaction.user.id != author_id:
        return False
    return await is_authorized_user(interaction.guild, interaction.user.id)


class FilterToggleSelect(Select):
    def __init__(self, guild_id: int, filter_data: dict, author_id: int):
        self.guild_id = guild_id
        self.author_id = author_id

        options = [
            discord.SelectOption(
                label=f,
                description=FILTER_DESCRIPTIONS.get(f, "")[:90],
                value=f,
                default=filter_data[f]["enabled"],
            )
            for f in ALL_FILTERS
        ]
        super().__init__(
            placeholder="Select filters to enable…",
            min_values=0,
            max_values=len(options),
            options=options,
            custom_id="automod_filter_select",
        )

    async def callback(self, interaction: discord.Interaction):
        if not await interaction_allowed(interaction, self.author_id):
            denied = build_simple_container(
                f"{E('CROSS')} You cannot interact with this panel."
            )
            v = LayoutView(timeout=None)
            v.add_item(denied)
            return await interaction.response.send_message(view=v, ephemeral=True)

        selected = set(self.values)
        for f in ALL_FILTERS:
            await set_filter(self.guild_id, f, enabled=(f in selected))

        new_data = await get_all_filter_data(self.guild_id)
        view: "AutoModMainView" = self.view
        view.refresh(new_data)
        await interaction.response.edit_message(view=view)


class AutoModMainView(LayoutView):
    def __init__(self, bot, guild_id: int, filter_data: dict, prefix: str, author_id: int, active: bool):
        super().__init__(timeout=180)
        self.bot = bot
        self.guild_id = guild_id
        self.filter_data = filter_data
        self.prefix = prefix
        self.author_id = author_id
        self.active = active
        self._build()

    def _build(self):
        self.clear_items()

        body = (
            f"*Configure individual filters below. Use `{self.prefix}automod settings` "
            f"to configure punishments, or `{self.prefix}automod rules` for "
            f"detailed trigger info.*\n\n"
            + _build_filter_text(self.filter_data)
        )

        section = Section(
            TextDisplay(f"# {E('CONFIG')}  AutoMod Configuration\n{body}"),
            accessory=Thumbnail(
                media=discord.UnfurledMediaItem(url=self.bot.user.display_avatar.url),
                description="AutoMod"
            )
        )

        select = FilterToggleSelect(self.guild_id, self.filter_data, self.author_id)

        settings_btn = Button(label="View Settings", style=discord.ButtonStyle.secondary, custom_id="am_view_settings")
        settings_btn.callback = self._open_settings

        rules_btn = Button(label="Show Rules", style=discord.ButtonStyle.secondary, custom_id="am_show_rules")
        rules_btn.callback = self._show_rules

        done_btn = Button(label="Setup Done", style=discord.ButtonStyle.success, custom_id="am_setup_done")
        done_btn.callback = self._setup_done

        status = "Enabled" if self.active else "Disabled"
        container = Container(
            section,
            Separator(),
            ActionRow(select),
            ActionRow(settings_btn, rules_btn, done_btn),
            Separator(),
            TextDisplay(f"-# Status: {status} • {self.prefix}automod enable/disable"),
            accent_color=ACCENT_COLOR
        )
        self.add_item(container)

    def refresh(self, new_data):
        self.filter_data = new_data
        self._build()

    async def _open_settings(self, interaction: discord.Interaction):
        if not await interaction_allowed(interaction, self.author_id):
            denied = build_simple_container(f"{E('CROSS')} Not your menu.")
            v = LayoutView(timeout=None)
            v.add_item(denied)
            return await interaction.response.send_message(view=v, ephemeral=True)

        data = await get_all_filter_data(self.guild_id)
        settings_view = AutoModSettingsView(self.bot, self.guild_id, data, self.prefix, self.author_id)
        await interaction.response.send_message(view=settings_view, ephemeral=True)

    async def _show_rules(self, interaction: discord.Interaction):
        if not await interaction_allowed(interaction, self.author_id):
            denied = build_simple_container(f"{E('CROSS')} Not your menu.")
            v = LayoutView(timeout=None)
            v.add_item(denied)
            return await interaction.response.send_message(view=v, ephemeral=True)
        rules = "\n\n".join(
            f"{E('ARROW')} **{f}**\n{RULES_TEXT.get(f, '')}"
            for f in ALL_FILTERS
        )
        rules += (
            f"\n\n{E('ARROW')} **Anti Badwords & Scam Links**\n"
            "Always active while AutoMod is enabled (no separate toggle).\n"
            "Punishment: Auto Mute (10m). Bypass: shared Whitelist -> AutoMod."
        )
        container = build_container(
            self.bot,
            title=f"{E('INFO')}  AutoMod Rules",
            body=rules[:3800],
            footer="Trigger rules for each filter"
        )
        v = LayoutView(timeout=None)
        v.add_item(container)
        await interaction.response.send_message(view=v, ephemeral=True)

    async def _setup_done(self, interaction: discord.Interaction):
        if not await interaction_allowed(interaction, self.author_id):
            denied = build_simple_container(f"{E('CROSS')} Not your menu.")
            v = LayoutView(timeout=None)
            v.add_item(denied)
            return await interaction.response.send_message(view=v, ephemeral=True)

        self.stop()
        done = build_simple_container(
            f"{E('CHECK')} **AutoMod setup complete!** Your server is now protected.",
            footer="Use .automod manage to reconfigure anytime"
        )
        v = LayoutView(timeout=None)
        v.add_item(done)
        await interaction.response.edit_message(view=v)


class FilterConfigSelect(Select):
    def __init__(self, guild_id: int, filter_data: dict, author_id: int):
        self.guild_id = guild_id
        self.author_id = author_id

        options = [
            discord.SelectOption(
                label=f,
                description=f"Action: {filter_data[f]['punishment']}",
                value=f,
            )
            for f in ALL_FILTERS if f != "Anti NSFW Link"
        ]
        super().__init__(
            placeholder="Select a filter to configure…",
            options=options,
            custom_id="automod_config_select",
        )

    async def callback(self, interaction: discord.Interaction):
        if not await interaction_allowed(interaction, self.author_id):
            denied = build_simple_container(f"{E('CROSS')} Not your menu.")
            v = LayoutView(timeout=None)
            v.add_item(denied)
            return await interaction.response.send_message(view=v, ephemeral=True)

        modal = FilterConfigModal(self.guild_id, self.values[0], self.author_id)
        await interaction.response.send_modal(modal)


class FilterConfigModal(discord.ui.Modal):
    def __init__(self, guild_id: int, filter_name: str, author_id: int):
        super().__init__(title=f"Configure: {filter_name}"[:45])
        self.guild_id = guild_id
        self.filter_name = filter_name
        self.author_id = author_id

        self.pun_input = discord.ui.TextInput(
            label="Punishment (Auto Mute / Kick / Ban / Delete)",
            placeholder="Auto Mute",
            default="Auto Mute",
            required=True,
            max_length=15,
        )
        self.add_item(self.pun_input)

    async def on_submit(self, interaction: discord.Interaction):
        if not await interaction_allowed(interaction, self.author_id):
            denied = build_simple_container(f"{E('CROSS')} Only the Server Owner or Extra Owner can do this.")
            v = LayoutView(timeout=None)
            v.add_item(denied)
            return await interaction.response.send_message(view=v, ephemeral=True)
        pun_raw = self.pun_input.value.strip().lower()
        valid = {
            "auto mute": "Auto Mute", "mute": "Auto Mute", "automute": "Auto Mute",
            "kick": "Kick", "ban": "Ban", "delete": "Delete", "del": "Delete",
        }
        pun = valid.get(pun_raw)
        if not pun:
            denied = build_simple_container(
                f"{E('CROSS')} Invalid punishment. Use: `Auto Mute`, `Kick`, `Ban`, `Delete`."
            )
            v = LayoutView(timeout=None)
            v.add_item(denied)
            return await interaction.response.send_message(view=v, ephemeral=True)

        await set_filter(self.guild_id, self.filter_name, punishment=pun)

        done = build_simple_container(
            f"{E('CHECK')} **{self.filter_name}** updated!\n"
            f"> Punishment: `{pun}`"
        )
        v = LayoutView(timeout=None)
        v.add_item(done)
        await interaction.response.send_message(view=v, ephemeral=True)


class AutoModSettingsView(LayoutView):
    def __init__(self, bot, guild_id: int, filter_data: dict, prefix: str, author_id: int):
        super().__init__(timeout=180)
        self.bot = bot
        self.guild_id = guild_id
        self.filter_data = filter_data
        self.prefix = prefix
        self.author_id = author_id
        self._build()

    def _build(self):
        self.clear_items()

        body = (
            f"*Configure the response for each filter. Trigger thresholds are listed "
            f"under `{self.prefix}automod rules`.*\n\n"
            + _build_settings_text(self.filter_data)
        )

        section = Section(
            TextDisplay(f"# {E('BAT')}  AutoMod Master Settings\n{body}"),
            accessory=Thumbnail(
                media=discord.UnfurledMediaItem(url=self.bot.user.display_avatar.url),
                description="AutoMod Settings"
            )
        )

        select = FilterConfigSelect(self.guild_id, self.filter_data, self.author_id)

        container = Container(
            section,
            Separator(),
            ActionRow(select),
            Separator(),
            TextDisplay(f"-# Select a filter above to edit its punishment"),
            accent_color=ACCENT_COLOR
        )
        self.add_item(container)


class ConfirmLayoutView(LayoutView):
    def __init__(self, bot, ctx, title: str, body: str):
        super().__init__(timeout=60)
        self.bot = bot
        self.ctx = ctx
        self.value = None

        section = Section(
            TextDisplay(f"# {title}\n{body}"),
            accessory=Thumbnail(
                media=discord.UnfurledMediaItem(url=bot.user.display_avatar.url),
                description="Confirmation"
            )
        )

        confirm_btn = Button(label="Confirm", style=discord.ButtonStyle.success, custom_id="am_confirm_yes")
        confirm_btn.callback = self._confirm

        cancel_btn = Button(label="Cancel", style=discord.ButtonStyle.danger, custom_id="am_confirm_no")
        cancel_btn.callback = self._cancel

        container = Container(
            section,
            Separator(),
            ActionRow(confirm_btn, cancel_btn),
            Separator(),
            TextDisplay("-# This action requires confirmation"),
            accent_color=ACCENT_COLOR
        )
        self.add_item(container)

    async def _confirm(self, interaction):
        self.value = True
        self.stop()
        await interaction.response.defer()

    async def _cancel(self, interaction):
        self.value = False
        self.stop()
        await interaction.response.defer()

    async def interaction_check(self, interaction):
        if not await interaction_allowed(interaction, self.ctx.author.id):
            denied = build_simple_container(f"{E('CROSS')} Not your menu.")
            v = LayoutView(timeout=None)
            v.add_item(denied)
            await interaction.response.send_message(view=v, ephemeral=True)
            return False
        return True


# Strike system: with the "Auto Mute" punishment, the first violations only delete
# the message; the mute is applied on the STRIKES_BEFORE_MUTE-th strike.
# Kick / Ban / Delete punishments are applied immediately as configured.
STRIKES_BEFORE_MUTE = 3
STRIKE_RESET_SECONDS = 30 * 60
_STRIKES: dict[tuple[int, int], tuple[int, float]] = {}


def _add_strike(guild_id: int, user_id: int) -> int:
    now = time.monotonic()
    count, last = _STRIKES.get((guild_id, user_id), (0, 0.0))
    if now - last > STRIKE_RESET_SECONDS:
        count = 0
    count += 1
    _STRIKES[(guild_id, user_id)] = (count, now)
    if len(_STRIKES) > 5000:
        cutoff = now - STRIKE_RESET_SECONDS
        for k in [k for k, v in _STRIKES.items() if v[1] < cutoff]:
            _STRIKES.pop(k, None)
    return count


async def _punish(member: discord.Member, channel: discord.TextChannel,
                  message, punishment: str, reason: str,
                  bot: commands.Bot, guild: discord.Guild, filter_name: str):
    if message is not None:
        processed = getattr(bot, "_automod_processed_messages", None)
        if processed is None:
            processed = (set(), deque())
            setattr(bot, "_automod_processed_messages", processed)
        processed_ids, processed_order = processed
        if message.id in processed_ids:
            return
        if len(processed_order) >= 4096:
            processed_ids.discard(processed_order.popleft())
        processed_order.append(message.id)
        processed_ids.add(message.id)

    try:
        if message:
            try:
                await message.delete()
            except discord.HTTPException:
                pass

        action_taken = None
        notify_text = None

        if punishment == "Auto Mute":
            mins = _MUTE_DURATIONS.get(filter_name, 5)
            strike = _add_strike(guild.id, member.id)
            if mins > 0 and strike < STRIKES_BEFORE_MUTE:
                action_taken = f"Message deleted • strike {strike}/{STRIKES_BEFORE_MUTE}"
                notify_text = (
                    f"{member.mention} — message deleted. "
                    f"**Warning {strike}/{STRIKES_BEFORE_MUTE}**: "
                    f"you will be muted at strike {STRIKES_BEFORE_MUTE}."
                )
            elif mins > 0:
                _STRIKES.pop((guild.id, member.id), None)
                await member.edit(
                    timed_out_until=discord.utils.utcnow() + timedelta(minutes=mins),
                    reason=reason,
                )
                action_taken = f"Muted for {mins}m"
                notify_text = timeout_line(member.mention, filter_name, mins)
            else:
                action_taken = "Message deleted"
        elif punishment == "Kick":
            await member.kick(reason=reason)
            action_taken = "Kicked"
        elif punishment == "Ban":
            await member.ban(reason=reason, delete_message_days=0)
            action_taken = "Banned"
        elif punishment == "Delete":
            action_taken = "Message deleted"

        if action_taken:
            notify = build_simple_container(
                (f"{E('CHECK')} {notify_text}\n-# Reason: {reason}") if notify_text else
                (f"{E('CHECK')} {member.mention} — **{action_taken}**\n"
                 f"-# Reason: {reason}")
            )
            v = LayoutView(timeout=None)
            v.add_item(notify)
            try:
                await channel.send(view=v, delete_after=20)
            except discord.HTTPException:
                pass

        log_ch_id = await get_log_channel(guild.id)
        if log_ch_id:
            log_ch = guild.get_channel(log_ch_id)
            if log_ch:
                log_body = (
                    f"**User:** {member.mention} (`{member.id}`)\n"
                    f"**Channel:** {channel.mention}\n"
                    f"**Action:** {action_taken or 'Deleted'}\n"
                    f"**Reason:** {reason}\n"
                    f"**Time:** <t:{int(datetime.now(timezone.utc).timestamp())}:F>"
                )
                section = Section(
                    TextDisplay(f"# {E('SHIELD')}  AutoMod — {filter_name}\n{log_body}"),
                    accessory=Thumbnail(
                        media=discord.UnfurledMediaItem(url=member.display_avatar.url),
                        description="Offender"
                    )
                )
                container = Container(
                    section,
                    Separator(),
                    TextDisplay(f"-# User ID: {member.id} • AutoMod Log"),
                    accent_color=ACCENT_COLOR
                )
                v = LayoutView(timeout=None)
                v.add_item(container)
                try:
                    await log_ch.send(view=v)
                except discord.HTTPException:
                    pass

    except (discord.Forbidden, discord.HTTPException):
        pass


async def _should_check(message: discord.Message, filter_name: str) -> bool:
    if not message.guild or message.author.bot:
        return False
    state = _SCAN_STATE.get()
    if state is not None and state["guild_id"] == message.guild.id:
        if not state["filters"].get(filter_name, False):
            return False
    else:
        if not await is_enabled(message.guild.id):
            return False
        if not await filter_enabled(message.guild.id, filter_name):
            return False
    if message.author.id == message.guild.owner_id:
        return False
    if message.author.id in OWNER_IDS:
        return False
    if message.author.guild_permissions.administrator:
        return False
    return True


def _not_enabled_view(ctx, bot) -> LayoutView:
    container = build_container(
        bot,
        title=f"{E('CROSS')}  AutoMod Not Enabled",
        body=(
            f"AutoMod is not enabled on **{ctx.guild.name}**.\n\n"
            f"> Status: {E('DISABLED')} Disabled\n"
            f"> Enable with `{ctx.prefix}automod enable`"
        ),
        footer=f"{ctx.guild.name}"
    )
    v = LayoutView(timeout=None)
    v.add_item(container)
    return v


class AutoMod(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._spam_cache: dict = defaultdict(list)
        self._similar_cache: dict = defaultdict(list)
        self.profanity = ProfanityEngine()

    async def _access_denied(self, ctx):
        container = build_simple_container(
            f"# {E('LOCK')} Access Restricted\n"
            f"> Only the **Server Owner** or a **Server Extra Owner** can use AutoMod.",
            footer=ctx.guild.name
        )
        v = LayoutView(timeout=None)
        v.add_item(container)
        await ctx.send(view=v)


    @commands.group(
        name="automod",
        aliases=["am", "amod"],
        invoke_without_command=True
    )
    @commands.guild_only()
    @commands.cooldown(1, 4, commands.BucketType.user)
    async def automod(self, ctx):
        if not await is_authorized(ctx):
            return await self._access_denied(ctx)

        active = await is_enabled(ctx.guild.id)
        if not active:
            return await ctx.send(view=_not_enabled_view(ctx, self.bot))

        filter_data = await get_all_filter_data(ctx.guild.id)
        view = AutoModMainView(
            self.bot, ctx.guild.id, filter_data, ctx.prefix, ctx.author.id, active
        )
        await ctx.send(view=view)

    @automod.command(name="help", aliases=["commands", "cmds"])
    @commands.guild_only()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def automod_help(self, ctx):
        try:
            from utils.category_help import send_category_help
            sent = await send_category_help(ctx, "automod", self.bot)
            if not sent:
                container = build_simple_container(
                    f"{E('CROSS')} AutoMod help category not found."
                )
                v = LayoutView(timeout=None)
                v.add_item(container)
                await ctx.send(view=v)
        except ImportError:
            container = build_simple_container(
                f"{E('CROSS')} Help system not available."
            )
            v = LayoutView(timeout=None)
            v.add_item(container)
            await ctx.send(view=v)

    @automod.command(name="enable")
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def automod_enable(self, ctx):
        if not await is_authorized(ctx):
            return await self._access_denied(ctx)

        if await is_enabled(ctx.guild.id):
            container = build_simple_container(
                f"{E('INFO')} AutoMod is already enabled. "
                f"Use `{ctx.prefix}automod manage` to configure filters."
            )
            v = LayoutView(timeout=None)
            v.add_item(container)
            return await ctx.send(view=v)

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT OR REPLACE INTO automod (guild_id, enabled) VALUES (?,1)", (ctx.guild.id,)
            )
            for f in ALL_FILTERS:
                await db.execute(
                    "INSERT OR IGNORE INTO automod_filters (guild_id, filter, enabled, punishment, heat) "
                    "VALUES (?,?,0,'Auto Mute',?)",
                    (ctx.guild.id, f, DEFAULT_HEAT.get(f, 15))
                )
            await db.commit()

        filter_data = await get_all_filter_data(ctx.guild.id)
        view = AutoModMainView(
            self.bot, ctx.guild.id, filter_data, ctx.prefix, ctx.author.id, True
        )
        await ctx.send(view=view)

    @automod.command(name="disable")
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def automod_disable(self, ctx):
        if not await is_authorized(ctx):
            return await self._access_denied(ctx)
        if not await is_enabled(ctx.guild.id):
            return await ctx.send(view=_not_enabled_view(ctx, self.bot))

        view = ConfirmLayoutView(
            self.bot, ctx,
            title=f"{E('WARN')}  Disable AutoMod?",
            body=(
                f"This turns AutoMod off for **{ctx.guild.name}**. "
                "Your filters, shared whitelist permissions, blacklist, and log channel will be kept."
            )
        )
        msg = await ctx.send(view=view)
        await view.wait()

        if not view.value:
            cancel = build_simple_container(f"{E('CROSS')} Cancelled.")
            v = LayoutView(timeout=None)
            v.add_item(cancel)
            return await msg.edit(view=v)

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE automod SET enabled=0 WHERE guild_id=?",
                (ctx.guild.id,),
            )
            await db.commit()

        done = build_simple_container(
            f"{E('CHECK')} **AutoMod disabled** for **{ctx.guild.name}**.\n"
            f"> Status: {E('DISABLED')}\n"
            f"> Re-enable with `{ctx.prefix}automod enable`"
        )
        v = LayoutView(timeout=None)
        v.add_item(done)
        await msg.edit(view=v)

    @automod.command(name="manage", aliases=["filters", "toggle"])
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def automod_manage(self, ctx):
        if not await is_authorized(ctx):
            return await self._access_denied(ctx)
        if not await is_enabled(ctx.guild.id):
            return await ctx.send(view=_not_enabled_view(ctx, self.bot))

        filter_data = await get_all_filter_data(ctx.guild.id)
        view = AutoModMainView(
            self.bot, ctx.guild.id, filter_data, ctx.prefix, ctx.author.id, True
        )
        await ctx.send(view=view)

    @automod.command(name="settings", aliases=["config", "panel"])
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def automod_settings(self, ctx):
        if not await is_authorized(ctx):
            return await self._access_denied(ctx)
        if not await is_enabled(ctx.guild.id):
            return await ctx.send(view=_not_enabled_view(ctx, self.bot))

        filter_data = await get_all_filter_data(ctx.guild.id)
        view = AutoModSettingsView(
            self.bot, ctx.guild.id, filter_data, ctx.prefix, ctx.author.id
        )
        await ctx.send(view=view)

    @automod.command(name="rules")
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def automod_rules(self, ctx):
        if not await is_authorized(ctx):
            return await self._access_denied(ctx)
        rules = "\n\n".join(
            f"{E('ARROW')} **{f}**\n{RULES_TEXT.get(f, '')}"
            for f in ALL_FILTERS
        )
        container = build_container(
            self.bot,
            title=f"{E('INFO')}  AutoMod Rules",
            body=rules[:3800],
            footer="Trigger rules for each filter"
        )
        v = LayoutView(timeout=None)
        v.add_item(container)
        await ctx.send(view=v)

    @automod.command(name="reset")
    @commands.guild_only()
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def automod_reset(self, ctx):
        if not await is_authorized(ctx):
            return await self._access_denied(ctx)

        view = ConfirmLayoutView(
            self.bot, ctx,
            title=f"{E('WARN')}  Reset AutoMod Config?",
            body=(
                "This will erase **AutoMod filters, settings, blacklist, logs, and old "
                "channel/role exclusions**. It will not change the shared member whitelist."
            )
        )
        msg = await ctx.send(view=view)
        await view.wait()

        if not view.value:
            cancel = build_simple_container(f"{E('CROSS')} Cancelled.")
            v = LayoutView(timeout=None)
            v.add_item(cancel)
            return await msg.edit(view=v)

        async with aiosqlite.connect(DB_PATH) as db:
            for tbl in ("automod", "automod_filters", "automod_ignored",
                        "automod_logging", "automod_blacklist"):
                await db.execute(f"DELETE FROM {tbl} WHERE guild_id=?", (ctx.guild.id,))
            await db.commit()

        done = build_simple_container(
            f"{E('CHECK')} AutoMod configuration reset for **{ctx.guild.name}**."
        )
        v = LayoutView(timeout=None)
        v.add_item(done)
        await msg.edit(view=v)

    @automod.command(name="logging", aliases=["log", "logs"])
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def automod_logging(self, ctx, channel: discord.TextChannel = None):
        if not await is_authorized(ctx):
            return await self._access_denied(ctx)
        if not await is_enabled(ctx.guild.id):
            return await ctx.send(view=_not_enabled_view(ctx, self.bot))

        if channel is None:
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute("DELETE FROM automod_logging WHERE guild_id=?", (ctx.guild.id,))
                await db.commit()
            container = build_simple_container(
                f"{E('CHECK')} AutoMod logs channel **reset**."
            )
            v = LayoutView(timeout=None)
            v.add_item(container)
            return await ctx.send(view=v)

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT OR REPLACE INTO automod_logging (guild_id, log_channel) VALUES (?,?)",
                (ctx.guild.id, channel.id)
            )
            await db.commit()

        container = build_simple_container(
            f"{E('CHECK')} AutoMod logs will be sent to {channel.mention}"
        )
        v = LayoutView(timeout=None)
        v.add_item(container)
        await ctx.send(view=v)


    @automod.group(name="blacklist", aliases=["bl", "words"], invoke_without_command=True)
    @commands.guild_only()
    @commands.cooldown(1, 4, commands.BucketType.user)
    async def blacklist(self, ctx):
        if not await is_authorized(ctx):
            return await self._access_denied(ctx)
        pre = ctx.prefix
        container = build_container(
            self.bot,
            title=f"{E('SHIELD')}  AutoMod Blacklist",
            body=(
                f"Manage blacklisted words. Messages containing these will be punished.\n\n"
                f"**Add:** `{pre}automod bl add <word>`\n"
                f"**Remove:** `{pre}automod bl remove <word>`\n"
                f"**List:** `{pre}automod bl list`"
            ),
            footer="Blacklist word management"
        )
        v = LayoutView(timeout=None)
        v.add_item(container)
        await ctx.send(view=v)

    @blacklist.command(name="add")
    @commands.guild_only()
    async def bl_add(self, ctx, *, word: str):
        if not await is_authorized(ctx):
            return await self._access_denied(ctx)
        if not await is_enabled(ctx.guild.id):
            return await ctx.send(view=_not_enabled_view(ctx, self.bot))
        word = word.strip()
        if not word or len(word) > 100:
            return await ctx.send("A blacklist entry must be between 1 and 100 characters.")

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT OR IGNORE INTO automod_blacklist (guild_id, word) VALUES (?,?)",
                (ctx.guild.id, word.lower())
            )
            await db.commit()

        container = build_simple_container(
            f"{E('CHECK')} Added `{word}` to the blacklist."
        )
        v = LayoutView(timeout=None)
        v.add_item(container)
        await ctx.send(view=v)

    @blacklist.command(name="remove", aliases=["del", "rm"])
    @commands.guild_only()
    async def bl_remove(self, ctx, *, word: str):
        if not await is_authorized(ctx):
            return await self._access_denied(ctx)

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "DELETE FROM automod_blacklist WHERE guild_id=? AND word=?",
                (ctx.guild.id, word.lower())
            )
            await db.commit()

        container = build_simple_container(
            f"{E('CHECK')} Removed `{word}` from the blacklist."
        )
        v = LayoutView(timeout=None)
        v.add_item(container)
        await ctx.send(view=v)

    @blacklist.command(name="list", aliases=["show", "view"])
    @commands.guild_only()
    async def bl_list(self, ctx):
        if not await is_authorized(ctx):
            return await self._access_denied(ctx)

        words = await get_blacklist(ctx.guild.id)
        body = (", ".join(f"`{w}`" for w in words) if words
                else "*No blacklisted words.*")

        container = build_container(
            self.bot,
            title=f"{E('SHIELD')}  Blacklisted Words — {ctx.guild.name}",
            body=body,
            footer=f"{len(words)} word(s)"
        )
        v = LayoutView(timeout=None)
        v.add_item(container)
        await ctx.send(view=v)


    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not message.guild or message.author.bot:
            return
        await self._scan_message(message, include_rate_checks=True)

    async def _scan_message(self, message: discord.Message, *, include_rate_checks: bool):
        if not await is_enabled(message.guild.id):
            return
        try:
            from utils.antinuke import is_whitelisted_for_feature
            if await is_whitelisted_for_feature(
                message.guild.id,
                message.author.id,
                "automod",
            ):
                return
        except Exception:
            pass
        # Built-in badword / scam-link filter: active whenever AutoMod is enabled
        # (the shared whitelist's AutoMod bypass was already checked above).
        await self._check_profanity(message)
        processed = getattr(self.bot, "_automod_processed_messages", None)
        if processed and message.id in processed[0]:
            return
        filter_data = await get_all_filter_data(message.guild.id)
        if not any(data["enabled"] for data in filter_data.values()):
            return
        state_token = _SCAN_STATE.set({
            "guild_id": message.guild.id,
            "filters": {name: data["enabled"] for name, data in filter_data.items()},
        })
        checks = [
            self._check_blacklist(message),
            self._check_invites(message),
            self._check_nsfw(message),
            self._check_mass_mention(message),
            self._check_caps(message),
            self._check_link(message),
            self._check_emoji_spam(message),
            self._check_attachment_spam(message),
            self._check_zalgo(message),
            self._check_charlimit(message),
            self._check_newline(message),
        ]
        if include_rate_checks:
            checks.extend((self._check_spam(message), self._check_similar(message)))
        processed = getattr(self.bot, "_automod_processed_messages", None)
        processed_ids = processed[0] if processed else set()
        try:
            for check in checks:
                await check
                if message.id in processed_ids:
                    break
        finally:
            _SCAN_STATE.reset(state_token)

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        if (
            after.guild is not None
            and not after.author.bot
            and (before.content != after.content or before.attachments != after.attachments)
        ):
            await self._scan_message(after, include_rate_checks=False)

    _LINK_RE    = re.compile(
        r"https?://\S+|www\.\S+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/\S*)?",
        re.I,
    )
    _INVITE_RE  = re.compile(
        r"(https?://)?(www\.)?(discord\.(gg|io|me|li)|discordapp\.com/invite|discord\.com/invite)/\S+",
        re.I,
    )
    _TRUSTED_MEDIA_HOSTS = (
        "tenor.com",
        "giphy.com",
        "cdn.discordapp.com",
        "media.discordapp.net",
    )
    _EMOJI_RE   = re.compile(
        r"<a?:[a-zA-Z0-9_]+:[0-9]+>|"
        r"[\U0001F600-\U0001F64F]|[\U0001F300-\U0001F5FF]|[\U0001F680-\U0001F6FF]|"
        r"[\U0001F700-\U0001FAFF]|[\U00002700-\U000027BF]|[\U0001F1E6-\U0001F1FF]"
    )
    _ZALGO_RE   = re.compile(r"[\u0300-\u036f\u0489]{3,}")
    _NSFW_WORDS = [
        "porn", "xxx", "nsfw", "xnxx", "onlyfans",
        "brazzers", "xhamster", "xvideos", "pornhub", "redtube",
    ]


    async def _check_spam(self, msg: discord.Message):
        if not await _should_check(msg, "Anti Spam"):
            return
        now = msg.created_at.timestamp()
        cache = self._spam_cache[(msg.guild.id, msg.author.id)]
        cache[:] = [t for t in cache if now - t < 10]
        cache.append(now)
        if len(cache) > 5:
            row = await get_filter_row(msg.guild.id, "Anti Spam")
            pun = row[1] if row else "Auto Mute"
            await _punish(msg.author, msg.channel, msg, pun, "Spam", self.bot, msg.guild, "Anti Spam")

    async def _check_caps(self, msg: discord.Message):
        if len(msg.content) < 45:
            return
        if not await _should_check(msg, "Anti Caps"):
            return
        letters = [c for c in msg.content if c.isalpha()]
        if not letters:
            return
        if sum(1 for c in letters if c.isupper()) / len(letters) > 0.70:
            row = await get_filter_row(msg.guild.id, "Anti Caps")
            pun = row[1] if row else "Auto Mute"
            await _punish(msg.author, msg.channel, msg, pun, "Excessive caps", self.bot, msg.guild, "Anti Caps")

    async def _check_link(self, msg: discord.Message):
        if not self._LINK_RE.search(msg.content):
            return
        if not await _should_check(msg, "Anti Link"):
            return
        if self._all_links_are_exempt(msg.content):
            return
        row = await get_filter_row(msg.guild.id, "Anti Link")
        pun = row[1] if row else "Auto Mute"
        await _punish(msg.author, msg.channel, msg, pun, "Unauthorized link", self.bot, msg.guild, "Anti Link")

    @classmethod
    def _all_links_are_exempt(cls, content: str) -> bool:
        for match in cls._LINK_RE.finditer(content):
            raw_url = match.group(0).rstrip(".,!?)]}>")
            if not raw_url or cls._INVITE_RE.search(raw_url):
                continue
            try:
                parsed = urlsplit(
                    raw_url if "://" in raw_url else f"https://{raw_url}"
                )
                host = (parsed.hostname or "").lower().rstrip(".")
            except ValueError:
                return False
            path = parsed.path.casefold()
            trusted_host = any(
                host == domain or host.endswith(f".{domain}")
                for domain in cls._TRUSTED_MEDIA_HOSTS
            )
            if (
                trusted_host
                or host == "open.spotify.com"
                or path.endswith(".gif")
            ):
                continue
            return False
        return True

    async def _check_invites(self, msg: discord.Message):
        if not self._INVITE_RE.search(msg.content):
            return
        if not await _should_check(msg, "Anti Invites"):
            return
        try:
            code = self._INVITE_RE.search(msg.content).group(0).rstrip(".,!?)]}>").split("/")[-1]
            guild_invites = await msg.guild.invites()
            if any(inv.code == code for inv in guild_invites):
                return
        except discord.Forbidden:
            pass
        except Exception:
            pass
        row = await get_filter_row(msg.guild.id, "Anti Invites")
        pun = row[1] if row else "Auto Mute"
        await _punish(msg.author, msg.channel, msg, pun, "Server invite", self.bot, msg.guild, "Anti Invites")

    async def _check_mass_mention(self, msg: discord.Message):
        mention_count = len(msg.mentions) + len(msg.role_mentions) + int(msg.mention_everyone)
        if mention_count < 5:
            return
        if not await _should_check(msg, "Anti Mass Mention"):
            return
        row = await get_filter_row(msg.guild.id, "Anti Mass Mention")
        pun = row[1] if row else "Auto Mute"
        await _punish(msg.author, msg.channel, msg, pun, "Mass mention", self.bot, msg.guild, "Anti Mass Mention")

    async def _check_emoji_spam(self, msg: discord.Message):
        if not await _should_check(msg, "Anti Emoji Spam"):
            return
        if len(self._EMOJI_RE.findall(msg.content)) > 5:
            row = await get_filter_row(msg.guild.id, "Anti Emoji Spam")
            pun = row[1] if row else "Auto Mute"
            await _punish(msg.author, msg.channel, msg, pun, "Emoji spam", self.bot, msg.guild, "Anti Emoji Spam")

    async def _check_nsfw(self, msg: discord.Message):
        if not await _should_check(msg, "Anti NSFW Link"):
            return
        if any(
            re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", msg.content, re.I)
            for word in self._NSFW_WORDS
        ):
            await _punish(msg.author, msg.channel, msg, "Delete", "NSFW content",
                          self.bot, msg.guild, "Anti NSFW Link")

    async def _check_attachment_spam(self, msg: discord.Message):
        if len(msg.attachments) < 4:
            return
        if not await _should_check(msg, "Anti Attachment Spam"):
            return
        row = await get_filter_row(msg.guild.id, "Anti Attachment Spam")
        pun = row[1] if row else "Auto Mute"
        await _punish(msg.author, msg.channel, msg, pun, "Attachment spam",
                      self.bot, msg.guild, "Anti Attachment Spam")

    async def _check_zalgo(self, msg: discord.Message):
        if not await _should_check(msg, "Anti Zalgo Spam"):
            return
        if self._ZALGO_RE.search(msg.content):
            await _punish(msg.author, msg.channel, msg, "Delete", "Zalgo text",
                          self.bot, msg.guild, "Anti Zalgo Spam")

    async def _check_similar(self, msg: discord.Message):
        if not await _should_check(msg, "Similar Message Spam"):
            return
        key = (msg.guild.id, msg.author.id)
        now = msg.created_at.timestamp()
        cache = self._similar_cache[key]
        cache[:] = [(c, t) for c, t in cache if now - t < 30]
        content = msg.content.lower().strip()
        if not content:
            return
        matches = sum(
            1 for c, _ in cache
            if len(set(c) & set(content)) / max(len(set(c) | set(content)), 1) > 0.85
        )
        cache.append((content, now))
        if matches >= 3:
            row = await get_filter_row(msg.guild.id, "Similar Message Spam")
            pun = row[1] if row else "Auto Mute"
            await _punish(msg.author, msg.channel, msg, pun, "Similar message spam",
                          self.bot, msg.guild, "Similar Message Spam")

    async def _check_charlimit(self, msg: discord.Message):
        if len(msg.content) < 1500:
            return
        if not await _should_check(msg, "Character Limit Spam"):
            return
        row = await get_filter_row(msg.guild.id, "Character Limit Spam")
        pun = row[1] if row else "Auto Mute"
        await _punish(msg.author, msg.channel, msg, pun, "Character limit exceeded",
                      self.bot, msg.guild, "Character Limit Spam")

    async def _check_newline(self, msg: discord.Message):
        if not await _should_check(msg, "New Line Spam"):
            return
        if msg.content.count("\n") > 10:
            await _punish(msg.author, msg.channel, msg, "Delete", "Newline spam",
                          self.bot, msg.guild, "New Line Spam")

    async def _check_profanity(self, msg: discord.Message):
        """Badwords (gali) + phishing links. No separate toggle: on with AutoMod."""
        if not msg.guild or msg.author.bot or not msg.content:
            return
        member = msg.author
        if not isinstance(member, discord.Member):
            return
        if member.id in OWNER_IDS or member.id == msg.guild.owner_id:
            return
        engine = self.profanity
        event = "gali"
        hit = engine.check_text(msg.content, msg.guild.id)
        if not hit:
            hit = engine.check_links(msg.content)
            event = "phishing"
        if not hit:
            return
        await _punish(member, msg.channel, msg, "Auto Mute",
                      event_label(event), self.bot, msg.guild, event)

    async def _check_blacklist(self, msg: discord.Message):
        if not await _should_check(msg, "Blacklist Word"):
            return
        words = await get_blacklist(msg.guild.id)
        if not words:
            return
        content = msg.content.casefold()
        for word in words:
            parts = word.casefold().split()
            if not parts:
                continue
            escaped = r"\s+".join(re.escape(part) for part in parts)
            if re.search(rf"(?<!\w){escaped}(?!\w)", content):
                row = await get_filter_row(msg.guild.id, "Blacklist Word")
                pun = row[1] if row else "Auto Mute"
                await _punish(msg.author, msg.channel, msg, pun,
                              f"Blacklisted word: {word}", self.bot, msg.guild, "Blacklist Word")
                return

    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild):
        async with aiosqlite.connect(DB_PATH) as db:
            for tbl in ("automod", "automod_filters", "automod_ignored",
                        "automod_logging", "automod_blacklist"):
                await db.execute(f"DELETE FROM {tbl} WHERE guild_id=?", (guild.id,))
            await db.commit()


async def setup(bot: commands.Bot):
    await init_db()
    await bot.add_cog(AutoMod(bot))
