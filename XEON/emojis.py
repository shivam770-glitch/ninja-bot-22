"""Emoji manager.

Every emoji is accessed by a KEY: E["SUCCESS"].

* By default plain unicode emojis are used, so the bot works without custom emojis.
* The PNGs in `emojis/` are uploaded to the Developer Portal as Application Emojis on
  bot start (scripts/upload_application_emojis.py) and saved to `emojis.uploaded.json`.
* To override manually, create `emojis.json` in the project root:
      {"SUCCESS": "<:success:123456789012345678>", "ERROR": "<a:err:123...>"}
  Those keys override the unicode defaults.
"""
import json
import re
from pathlib import Path

import discord

ROOT = Path(__file__).resolve().parent.parent
# Later files override earlier ones (emojis.json has the highest priority).
OVERRIDE_FILES = ("emojis.uploaded.json", "emojis.json")

# Used when a key is missing or a custom emoji is invalid.
FALLBACK_EMOJI = discord.PartialEmoji(name="▫️")
_DEFAULT = "▫️"

DEFAULTS = {
    # ── general / status ──
    "SUCCESS": "✅", "ERROR": "❌", "DENIED": "🚫", "INFO": "ℹ️",
    "WARNING": "⚠️", "LOADING": "⏳", "ARROW": "➜", "DOT": "•",
    "PROMPT": "❓", "CONFIRM": "✅", "REMOVE": "❌", "DELETE": "🗑️",
    "TRASH": "🗑️", "ENABLED": "🟢", "DISABLED": "🔴", "GLOBAL": "🌐",
    # ── antinuke panel (animated GIFs in emojis/ override these once uploaded) ──
    "AN_ON": "✅", "AN_OFF": "❌", "AN_PARTIAL": "⚠️", "AN_SHIELD": "🛡️", "AN_WARN": "⚠️",
    "W_SWORDS": "⚔️", "W_CHAT": "💬", "W_GAME": "🎮", "W_TICKET": "🎫", "W_RULES": "📜", "W_CROWN": "👑",
    "TOGGLE_ON": "🟢", "TOGGLE_OFF": "⚪", "HEAD_ARROW": "▶️",
    # ── moderation / utility ──
    "MODERATOR": "🛡️", "MODERATION": "🔨", "TARGET": "🎯", "REASON": "📝",
    "CHANNEL": "📢", "LOCK": "🔒", "UNLOCK": "🔓", "HIDE": "🙈",
    "UNHIDE": "👁️", "SNIPE": "🔫", "SLOW": "🐢", "NUKE": "💥", "MUTE": "🔇",
    # ── system / stats ──
    "PING": "🏓", "UPTIME": "⏱️", "SYSTEM": "🖥️", "MEMORY": "🧠",
    "CPU": "⚙️", "SHARD_OK": "🟢",
    # ── pagination ──
    "FIRST": "⏮️", "PREV": "◀️", "NEXT": "▶️", "LAST": "⏭️",
    # ── ticket ──
    "TICKET": "🎫", "VM_LOCK": "🔒", "VM_UNLOCK": "🔓", "VM_CLAIM": "🙋",
    "VM_BAN": "⛔", "VM_RENAME": "✏️",
    # ── help categories ──
    "SECURITY": "🔐", "AUTOMOD": "🤖", "PARTNERS": "🤝", "ZBAT": "🎭",
    "SPONSOR": "🧾", "SNAP": "📌", "GIFTBOX": "🎁", "GREET": "👋",
    "PROFILE": "👤", "VIP": "💎", "ZCROWN": "👑", "REACTIONROLE": "🎭",
    "ROLEPLAY": "📊",
    # ── premium ──
    "PREMIUM": "💎", "CROWN": "👑", "STAR": "⭐", "CLOCK": "🕒",
    "AVATAR": "🖼️", "NAME": "🏷️", "BANNER": "🏞️", "SETTINGS": "⚙️",
    "SERVER": "🏠", "USER": "👤", "SLOT": "🎰", "SHIELD": "🛡️",
    "SUPPORT": "🛟", "ACTIVATE": "🔑",
    # ── help menu categories / navigation ──
    "CAT_ANTINUKE": "🛡️", "CAT_AUTOMOD": "🤖", "CAT_MODERATION": "🔨", "CAT_GENERAL": "✨",
    "CAT_UTILITY": "⚙️", "CAT_WELCOME": "👋", "CAT_TICKET": "🎫", "CAT_REACTION": "😀",
    "CAT_MUSIC": "🎵", "CAT_GIVEAWAY": "🎁", "CAT_LOGGING": "📜", "CAT_AUTOROLE": "👥",
    "CAT_EMBED": "🖼️", "CAT_AUTOMATIONS": "⚡", "CAT_NOPREFIX": "⭐", "CAT_PREMIUM": "💎",
    "GUARDIAN": "👑", "AUTOPOST": "🖼️", "CAT_AUTOPOST": "🖼️",
    # ── Join to Create (temp voice) ──
    "J2C": "🎙️", "CAT_J2C": "🎙️", "VC_RENAME": "✏️", "VC_LIMIT": "👥", "VC_LOCK": "🔒",
    "VC_WAIT": "⏳", "VC_TRUST": "🤝", "VC_UNTRUST": "🚷", "VC_INVITE": "🔗", "VC_KICK": "👢",
    "VC_BAN": "⛔", "VC_UNBAN": "✅", "VC_CLAIM": "👑", "VC_TRANSFER": "🔁", "VC_DELETE": "🗑️",
    "CAT_TRACKER": "🎯", "CAT_PROFANITY": "🔇", "CAT_ANNOUNCE": "📢", "CAT_WHITELIST": "✅", "CAT_REVIEW": "💬", "CAT_BOOST": "💎",
    "NAV_PREV": "◀️", "NAV_NEXT": "▶️", "NAV_HOME": "🏠", "NAV_MENU": "📋", "NAV_GRID": "🔳",
    # ── fun & games ──
    "CAT_FUN": "🎮", "FUN_HEART": "💞", "FUN_COIN": "🪙", "FUN_DICE": "🎲", "FUN_RPS": "✊",
    "FUN_8BALL": "🎱", "FUN_SLOTS": "🎰", "FUN_TRIVIA": "❓", "FUN_TYPE": "⌨️",
    "FUN_GUESS": "🔢", "FUN_MEME": "😂", "FUN_JOKE": "🤣", "FUN_CALL": "📞",
    "FUN_POST": "📝", "FUN_TROPHY": "🏆", "FUN_WASTED": "💀",
    # ── music player buttons ──
    "MUSIC_PLAY": "▶️", "MUSIC_PAUSE": "⏸️", "MUSIC_SKIP": "⏭️", "MUSIC_STOP": "⏹️",
    "MUSIC_LOOP": "🔁", "MUSIC_SHUFFLE": "🔀", "MUSIC_VOLDOWN": "🔉", "MUSIC_VOLUP": "🔊",
    "MUSIC_AUTOPLAY": "✨", "MUSIC_247": "♾️", "MUSIC_QUEUE": "📜",
}


class EmojiManager:
    def __init__(self):
        self._data = dict(DEFAULTS)
        self.reload()

    def reload(self):
        """Reload defaults + emojis.json / emojis.uploaded.json."""
        self._data = dict(DEFAULTS)
        for name in OVERRIDE_FILES:
            path = ROOT / name
            try:
                if path.exists():
                    loaded = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        for k, v in loaded.items():
                            if isinstance(v, str) and v.strip():
                                self._data[str(k).upper()] = v.strip()
            except Exception as err:
                print(f"[emojis] {name} read failed: {err}")

    def __getitem__(self, key: str) -> str:
        # Never raises KeyError - an unknown key returns the default emoji.
        return self._data.get(str(key).upper(), _DEFAULT)

    def __getattr__(self, key: str) -> str:
        # Allows E.SUCCESS as well as E["SUCCESS"]; never raises for emoji names.
        if key.startswith("_"):
            raise AttributeError(key)
        return self._data.get(key.upper(), _DEFAULT)

    def get(self, key: str, default: str = _DEFAULT) -> str:
        return self._data.get(str(key).upper(), default)

    def __contains__(self, key: str) -> bool:
        return str(key).upper() in self._data


E = EmojiManager()


_EMOJI_RE = re.compile(r"^<(a?):(\w+):(\d+)>$")


def partial(key: str) -> discord.PartialEmoji:
    """E[key] as a PartialEmoji (custom emoji or unicode), used in buttons and selects."""
    value = E[key]
    m = _EMOJI_RE.match(value)
    if m:
        return discord.PartialEmoji(name=m.group(2), id=int(m.group(3)), animated=bool(m.group(1)))
    return discord.PartialEmoji(name=value)
