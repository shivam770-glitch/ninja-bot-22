import asyncio
import hashlib
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import discord
from discord.ext import commands, tasks

from utils.config import (
    BOT_NAME, DEFAULT_PREFIX, INVITE_URL, OWNER_IDS, SUPPORT_SERVER, WEBSITE,
    DEVELOPER_NAME,
)

# --- Render Web Service Keep-Alive Server ---
class _KeepAliveHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is running!")

    def log_message(self, format, *args):
        return  # Logs clean rakhne ke liye HTTP request logs band


def _run_keep_alive():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), _KeepAliveHandler)
    server.serve_forever()


threading.Thread(target=_run_keep_alive, daemon=True).start()
# --------------------------------------------

COGS = [
    "cogs.prefix",
    "cogs.ping",
    "cogs.stats",
    "cogs.moderation",
    "cogs.purge",
    "cogs.role",
    "cogs.channelinfo",
    "cogs.general",
    "cogs.list_cmds",
    "cogs.roleinfo",
    "cogs.serverinfo",
    "cogs.ticket",
    "cogs.userinfo",
    "cogs.profile",
    "cogs.embeds",
    "cogs.devjsk",
    "cogs.noprefix",
    "cogs.guild_join",
    "cogs.guild_roles",
    "cogs.announce",
    "cogs.mention_reply",
    "cogs.giveaway",
    "cogs.welcome",
    "cogs.tracker",
    "cogs.autosetup",
    "cogs.autorole",
    "cogs.autoresponder",
    "cogs.fun",
    "cogs.autoreact",
    "cogs.autopost",
    "cogs.j2c",
    "cogs.reactionrole",
    "cogs.logging",
    "cogs.antinuke_core",
    "cogs.antinuke_modules",
    "cogs.antinuke_burst",
    "cogs.whitelist",
    "cogs.owner",
    "cogs.review",
    "cogs.boost",
    "cogs.temprole",
    "cogs.automod",
    "cogs.music",
    "cogs.player",
    "cogs.filters",
    "cogs.lyrics",
    "cogs.help",
    "cogs.premium",
    "cogs.webhook_logger",
]


STATUS_FILE = Path("data/bot_status.json")
STATUS_MAP = {
    "online": discord.Status.online,
    "idle": discord.Status.idle,
    "dnd": discord.Status.dnd,
    "offline": discord.Status.invisible,
}


def _load_status() -> str:
    """Saved presence (default: dnd)."""
    try:
        name = json.loads(STATUS_FILE.read_text(encoding="utf-8")).get("status", "dnd")
        return name if name in STATUS_MAP else "dnd"
    except Exception:
        return "dnd"


def _save_status(name: str) -> None:
    try:
        STATUS_FILE.parent.mkdir(exist_ok=True)
        STATUS_FILE.write_text(json.dumps({"status": name}), encoding="utf-8")
    except Exception as e:
        print(f"Status save error: {e}")


def _get_prefix(bot, message: discord.Message):
    """Server prefix + @mention (e.g. `@Supra help`)."""
    prefix = DEFAULT_PREFIX
    if message.guild:
        try:
            from cogs.prefix import get_prefix
            prefix = get_prefix(message.guild.id)
        except Exception:
            prefix = DEFAULT_PREFIX
    return commands.when_mentioned_or(prefix)(bot, message)


class XEON(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix=_get_prefix,
            intents=discord.Intents.all(),
            help_command=None,
            case_insensitive=True,
            allowed_mentions=discord.AllowedMentions(
                everyone=False, users=False, roles=False, replied_user=False,
            ),
            status=STATUS_MAP[_load_status()],
        )
        # Fix for: AttributeError: 'XEON' object has no attribute 'shard_ids'
        self.shard_ids = [0]
        self.shard_count = 1

        self.status_name = _load_status()
        self.start_time = time.time()
        self.BOT_NAME = BOT_NAME
        self.DEFAULT_PREFIX = DEFAULT_PREFIX
        self.WEBSITE = WEBSITE
        self.SUPPORT_SERVER = SUPPORT_SERVER
        self.INVITE_URL = INVITE_URL
        self.OWNER_IDS = OWNER_IDS
        self.status_index = 0

    async def close(self):
        from utils.music_store import close_music_services
        try:
            await close_music_services(self)
        finally:
            await super().close()

    async def _load_app_owners(self):
        """Bot owner = anyone in OWNER_IDS (.env) + the owner / team of the Discord application.
        OWNER_IDS is a shared mutable set, so every cog sees the additions."""
        try:
            app = await self.application_info()
            ids = {m.id for m in app.team.members} if app.team else {app.owner.id}
            OWNER_IDS.update(ids)
        except Exception as e:
            print(f"Could not fetch application owner: {e}")
        self.owner_ids = set(OWNER_IDS)
        print(f"Bot owners: {len(OWNER_IDS)}")

    async def setup_hook(self):
        await self._load_app_owners()
        from utils.music_store import init_music_services
        await init_music_services(self)      # bot.db / bot.redis / bot.session for the music cogs
        for cog in COGS:
            try:
                await self.load_extension(cog)
                print(f"Loaded: {cog}")
            except Exception as err:
                print(f"Failed: {cog} - {err}")
        await self._sync_slash_if_changed()

    async def _sync_slash_if_changed(self):
        """Sync slash commands (/auto respond ..., hybrid commands) only when the set changed."""
        try:
            names = sorted(c.qualified_name for c in self.tree.walk_commands())
            digest = hashlib.sha1("|".join(names).encode()).hexdigest()
            marker = Path("data/slash_hash.txt")
            if marker.exists() and marker.read_text(encoding="utf-8").strip() == digest:
                return
            synced = await self.tree.sync()
            marker.parent.mkdir(exist_ok=True)
            marker.write_text(digest, encoding="utf-8")
            print(f"Slash commands synced: {len(synced)}")
        except Exception as err:
            print(f"Slash sync failed (use the 'dev sync' command later): {err}")

    async def on_ready(self):
        print(f"{BOT_NAME} is online as {self.user} | "
              f"{len(self.guilds)} guilds | "
              f"{sum(g.member_count or 0 for g in self.guilds)} users")
        await self.apply_status()
        if not self.rotate_status.is_running():
            self.rotate_status.start()

    def _watching_lines(self) -> list[str]:
        servers = len(self.guilds)
        members = sum(g.member_count or 0 for g in self.guilds)
        return [
            f"{servers:,} servers | {members:,} members",
            f"{BOT_NAME} | {DEFAULT_PREFIX}help",
            f"{members:,} members across {servers:,} servers",
            f"Developed by {DEVELOPER_NAME}",
        ]

    async def apply_status(self, name: str | None = None, *, save: bool = False):
        """Set online / idle / dnd / offline. The 'Watching' activity is always kept."""
        if name:
            self.status_name = name
            if save:
                _save_status(name)
        lines = self._watching_lines()
        await self.change_presence(
            status=STATUS_MAP[self.status_name],
            activity=discord.Activity(type=discord.ActivityType.watching,
                                      name=lines[self.status_index % len(lines)]),
        )

    @tasks.loop(seconds=15)
    async def rotate_status(self):
        try:
            await self.apply_status()
            self.status_index = (self.status_index + 1) % 4
        except Exception as e:
            print(f"Status error: {e}")

    @rotate_status.before_loop
    async def before_rotate_status(self):
        await self.wait_until_ready()

    async def on_message(self, message: discord.Message):
        if message.author.bot:
            return

        ctx = await self.get_context(message)

        if message.guild:
            try:
                from cogs.prefix import is_ignored
            except Exception:
                is_ignored = None
            if is_ignored and is_ignored(message.guild.id, message.channel.id):
                if ctx.command and ctx.command.qualified_name in ("ignore", "unignore", "ignorelist"):
                    await self.invoke(ctx)
                return

        if ctx.prefix and not ctx.command:
            try:
                from utils.category_help import get_category, CategoryHelpView

                raw = message.content[len(ctx.prefix):].strip()
                query = raw.lower().split()[0] if raw else ""
                if query:
                    cat_key, cat_data = get_category(query)
                    if cat_key and cat_data:
                        view = CategoryHelpView(
                            ctx=ctx,
                            category_key=cat_key,
                            category_data=cat_data,
                            bot_name=self.BOT_NAME,
                            prefix=ctx.prefix,
                        )
                        return await message.channel.send(view=view)
            except Exception:
                pass

        await self.process_commands(message)

    async def on_command_error(self, ctx, error):
        from utils.ui import denied_container
        from utils.cmd_help import cmd_usage_view

        if isinstance(error, commands.CommandNotFound):
            return
        from utils.is_owner import SilentNotOwner     # music cogs already replied themselves
        if isinstance(error, SilentNotOwner) or isinstance(getattr(error, "original", None), SilentNotOwner):
            return
        # owner-only commands (ohelp / customize) stay invisible to everyone else
        if isinstance(error, commands.CheckFailure) and getattr(ctx.command, "cog_name", None) == "Owner":
            return

        if isinstance(error, (commands.MissingRequiredArgument, commands.BadArgument)) \
                and not isinstance(error, (commands.MemberNotFound, commands.RoleNotFound)):
            view = cmd_usage_view(ctx.prefix, ctx.command.name)
            if view:
                return await ctx.send(view=view)
            if isinstance(error, commands.MissingRequiredArgument):
                return await ctx.send(**denied_container(f"Missing argument: `{error.param.name}`"))
            return await ctx.send(**denied_container(f"Invalid argument: `{error}`"))

        custom_msg = getattr(error, "user_message", None)
        if custom_msg:
            return await ctx.send(**denied_container(custom_msg))

        messages = (
            (commands.MissingPermissions, "You don't have permission to use this command!"),
            (commands.BotMissingPermissions, "I don't have the required permissions!"),
            (commands.MemberNotFound, "Member not found! Please mention a valid member."),
            (commands.RoleNotFound, "Role not found! Please mention a valid role."),
            (commands.CheckFailure, "You don't have permission to use this command!"),
        )
        for exc_type, text in messages:
            if isinstance(error, exc_type):
                return await ctx.send(**denied_container(text))

        if isinstance(error, commands.CommandOnCooldown):
            return await ctx.send(**denied_container(
                f"Command on cooldown! Try again in `{error.retry_after:.1f}s`"
            ))

        # Anything else: never fail silently - log the traceback and tell the user.
        import traceback
        original = getattr(error, "original", error)
        print(f"[command error] {ctx.command}: {original!r}")
        traceback.print_exception(type(original), original, original.__traceback__)
        try:
            await ctx.send(**denied_container(
                f"Command failed: `{type(original).__name__}: {str(original)[:150]}`"
            ))
        except Exception:
            pass


async def _auto_upload_emojis():
    """On start, upload the PNGs in emojis/ to the Developer Portal.
    Emojis that are already uploaded are skipped, so this is safe on every start."""
    try:
        sys.path.insert(0, str(Path(__file__).parent))
        from scripts.upload_application_emojis import run as upload_run
        from XEON.emojis import E as emoji_map
        await upload_run()
        emoji_map.reload()
    except (Exception, SystemExit) as e:
        print(f"Emoji upload failed ({e}), using fallback unicode emojis.")


async def _start():
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        print("DISCORD_TOKEN is missing in .env")
        return
    await _auto_upload_emojis()
    async with bot:
        await bot.start(token)


bot = XEON()

if __name__ == "__main__":
    try:
        asyncio.run(_start())
    except KeyboardInterrupt:
        print("Bot stopped.")
