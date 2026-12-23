import os

import discord
from dotenv import load_dotenv

load_dotenv()


def _ids(raw: str) -> set[int]:
    # a mutable set on purpose: main.py adds the Discord application owner(s) at startup
    return set(int(x) for x in raw.replace(";", ",").split(",") if x.strip().isdigit())


def _int(raw: str) -> int:
    return int(raw) if raw.strip().isdigit() else 0


BOT_NAME = "Supra"
DEVELOPER_NAME = "Abhinandan"
FOOTER_CREDIT = f"Developed by {DEVELOPER_NAME}"
DEFAULT_PREFIX = os.getenv("BOT_PREFIX", "&")

OWNER_IDS = _ids(os.getenv("OWNER_IDS", ""))
CLIENT_ID = os.getenv("CLIENT_ID", "").strip()

_BOT_PERMISSIONS = discord.Permissions(
    view_channel=True,
    send_messages=True,
    embed_links=True,
    attach_files=True,
    read_message_history=True,
    add_reactions=True,
    manage_messages=True,
    manage_channels=True,
    manage_roles=True,
    manage_emojis_and_stickers=True,
    manage_webhooks=True,
    view_audit_log=True,
    manage_guild=True,
    ban_members=True,
    kick_members=True,
    moderate_members=True,
    manage_nicknames=True,
    connect=True,
    speak=True,
    use_voice_activation=True,
    move_members=True,
    mute_members=True,
    deafen_members=True,
    create_instant_invite=True,
).value

INVITE_URL = os.getenv("INVITE_URL") or (
    f"https://discord.com/oauth2/authorize?client_id={CLIENT_ID}"
    f"&permissions={_BOT_PERMISSIONS}&integration_type=0&scope=bot+applications.commands"
    if CLIENT_ID
    else "https://discord.com/app"
)
SUPPORT_SERVER = os.getenv("SUPPORT_SERVER") or INVITE_URL
WEBSITE = os.getenv("WEBSITE") or SUPPORT_SERVER
STATUS_PAGE = os.getenv("STATUS_PAGE") or SUPPORT_SERVER

NOPREFIX_LOG_CHANNEL_ID = _int(os.getenv("NOPREFIX_LOG_CHANNEL_ID", ""))
NOPREFIX_CLAIM_CHANNEL_ID = _int(os.getenv("NOPREFIX_CLAIM_CHANNEL_ID", ""))

WEBHOOK_COMMANDS = os.getenv("WEBHOOK_COMMANDS", "")
WEBHOOK_GUILD_JOIN = os.getenv("WEBHOOK_GUILD_JOIN", "")
WEBHOOK_GUILD_LEAVE = os.getenv("WEBHOOK_GUILD_LEAVE", "")
WEBHOOK_ERRORS = os.getenv("WEBHOOK_ERRORS", "")
WEBHOOK_READY = os.getenv("WEBHOOK_READY", "")
