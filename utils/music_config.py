"""Music settings for the Mythos-based player (replaces Mythos' data/config.json).

Everything can be overridden from .env:
  LAVALINK_HOST / LAVALINK_PORT / LAVALINK_PASSWORD / LAVALINK_SECURE  - your own node (tried first)
  MUSIC_DEFAULT_SOURCE  - ytsearch (default) | spsearch | scsearch | amsearch | dzsearch ...
Only use spsearch/amsearch/dzsearch/... if your Lavalink node has the LavaSrc plugin.
"""
import os

import discord

from utils.config import SUPPORT_SERVER

default_color = discord.Color(0x2B2D31)
support_url = SUPPORT_SERVER or ""

default_source = os.getenv("MUSIC_DEFAULT_SOURCE", "ytsearch").strip() or "ytsearch"

# Plain unicode icons (Mythos' own custom emojis only exist on Mythos' application).
source_emojis = {
    "ytsearch": "▶️",
    "spsearch": "🟢",
    "amsearch": "🍎",
    "scsearch": "🟠",
    "dzsearch": "🔵",
    "jssearch": "🎶",
    "gnsearch": "🎶",
    "azsearch": "🛒",
    "pdsearch": "🎧",
}

nodes: dict[str, dict] = {}

_host = os.getenv("LAVALINK_HOST", "").strip()
if _host:
    nodes["main"] = {
        "host": _host,
        "port": int(os.getenv("LAVALINK_PORT", "2333") or 2333),
        "password": os.getenv("LAVALINK_PASSWORD", "youshallnotpass"),
        "identifier": "main",
        "secure": os.getenv("LAVALINK_SECURE", "false").strip().lower() in ("1", "true", "yes", "on"),
    }

# Free public Lavalink v4 nodes (backups). They can go offline any time - for a stable
# bot, host your own Lavalink and put it in .env.
for _id, _h, _p, _pw, _s in (
    ("serenetia-ssl", "lavalinkv4.serenetia.com", 443, "https://seretia.link/discord", True),
    ("serenetia", "lavalinkv4.serenetia.com", 80, "https://seretia.link/discord", False),
    ("jirayu-ssl", "lavalink.jirayu.net", 443, "youshallnotpass", True),
    ("millohost-ssl", "lava-v4.millohost.my.id", 443, "https://discord.gg/mjS5J2K3ep", True),
):
    nodes[_id] = {"host": _h, "port": _p, "password": _pw, "identifier": _id, "secure": _s}
