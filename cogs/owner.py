"""Owner-only tools: `ohelp` and per-server bot customisation.

* `ohelp` lists every owner command. Only members of OWNER_IDS can use it.
* `customize` changes how the bot looks in ONE server only (server nickname, avatar, banner,
  bio) through Discord's per-server bot profile. Every other server keeps the normal look.
"""
import base64
import re

import aiohttp
import discord
from discord import ui
from discord.ext import commands
from discord.http import Route

from utils.config import OWNER_IDS

MAX_IMAGE_BYTES = 10 * 1024 * 1024
URL_RE = re.compile(r"^https?://\S+$", re.I)


def owner_only():
    async def predicate(ctx: commands.Context) -> bool:
        return ctx.author.id in OWNER_IDS      # silently ignored for everyone else
    return commands.check(predicate)


def _view(title: str, body: str) -> ui.LayoutView:
    view = ui.LayoutView(timeout=None)
    view.add_item(ui.Container(
        ui.TextDisplay(f"## {title}"),
        ui.Separator(),
        ui.TextDisplay(body),
        accent_color=0x000000,
    ))
    return view


def _help_view(p: str) -> ui.LayoutView:
    body = (
        "__**Customisation (this server only)**__\n"
        f"`{p}customize` - show the customisation panel help\n"
        f"`{p}customize name <text>` - bot nickname here\n"
        f"`{p}customize avatar <url>` - bot avatar here (or attach an image)\n"
        f"`{p}customize banner <url>` - bot banner here (or attach an image)\n"
        f"`{p}customize bio <text>` - bot bio here\n"
        f"`{p}customize view` - show current server look\n"
        f"`{p}customize reset` - restore the normal look in this server\n"
        f"`{p}customize <server_id> ...` - same, for another server (e.g. `{p}customize 123 name Supra`)\n\n"
        "__**Bot status**__\n"
        f"`{p}botstatus <online|idle|dnd|offline>` - change the bot's presence (saved across restarts)\n"
        f"`{p}botstatus` - show the current status\n"
        "The bot always shows `Watching <servers> | <members>`.\n\n"
        "__**NoPrefix**__\n"
        f"`{p}np` - NoPrefix help  |  `{p}np add @user`  |  `{p}np remove @user`\n"
        f"`{p}np list`  |  `{p}np check @user`  |  `{p}np setup`\n\n"
        "__**Premium**__\n"
        f"`{p}addprem <server_id|@user> [count]`  |  `{p}removeprem <server_id|@user>`\n\n"
        "__**Developer tools**__\n"
        f"`{p}dev` - full developer menu (py, sh, restart, shutdown, reload, guilds, "
        "guildinfo, leaveserver, announce, dm, blacklist, setstatus, sql ...)\n\n"
        f"-# Owner commands are only visible and usable by the bot owner."
    )
    return _view("Owner Commands", body)


class Owner(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ───────────────────────── helpers ─────────────────────────
    async def _image_data_uri(self, ctx: commands.Context, url: str | None) -> str | None:
        if url is None and ctx.message.attachments:
            url = ctx.message.attachments[0].url
        if not url or not URL_RE.match(url.strip("<>")):
            raise ValueError("Give an image URL or attach an image.")
        async with aiohttp.ClientSession() as s:
            async with s.get(url.strip("<>")) as r:
                if r.status != 200:
                    raise ValueError(f"Could not download the image (HTTP {r.status}).")
                data = await r.read()
                ctype = (r.content_type or "").lower()
        if len(data) > MAX_IMAGE_BYTES:
            raise ValueError("Image is too large (max 10 MB).")
        if ctype not in ("image/png", "image/jpeg", "image/gif", "image/webp"):
            raise ValueError("Use a PNG, JPG, GIF or WEBP image.")
        return f"data:{ctype};base64,{base64.b64encode(data).decode()}"

    async def _patch_profile(self, guild_id: int, payload: dict):
        route = Route("PATCH", "/guilds/{guild_id}/members/@me", guild_id=guild_id)
        await self.bot.http.request(route, json=payload, reason="Supra owner customisation")

    def _target(self, ctx, first: str | None, rest: str):
        """Allow `customize <guild_id> sub ...` for another server."""
        guild = ctx.guild
        if first and first.isdigit() and len(first) >= 15:
            g = self.bot.get_guild(int(first))
            if g is None:
                raise ValueError("I am not in that server.")
            return g, rest
        return guild, ((first + " " + rest).strip() if first else rest)

    # ───────────────────────── commands ─────────────────────────
    @commands.command(name="ohelp", aliases=["ownerhelp", "oh"])
    @owner_only()
    async def ohelp(self, ctx: commands.Context):
        await ctx.send(view=_help_view(ctx.prefix))

    @commands.command(name="botstatus", aliases=["bstatus", "presence"])
    @owner_only()
    async def botstatus(self, ctx: commands.Context, mode: str = None):
        """Owner: set the bot to online / idle / dnd / offline."""
        names = {"online": "Online", "idle": "Idle", "dnd": "Do Not Disturb", "offline": "Offline (invisible)"}
        aliases = {"invisible": "offline", "invis": "offline", "donotdisturb": "dnd", "busy": "dnd", "away": "idle"}
        if mode is None:
            cur = getattr(self.bot, "status_name", "dnd")
            return await ctx.send(view=_view("Bot Status", f"Current status: **{names[cur]}**\n"
                                                           f"Use `{ctx.prefix}botstatus online|idle|dnd|offline`."))
        key = aliases.get(mode.lower(), mode.lower())
        if key not in names:
            return await ctx.send(view=_view("Bot Status", "Choose one of: `online`, `idle`, `dnd`, `offline`."))
        await self.bot.apply_status(key, save=True)
        await ctx.send(view=_view("Bot Status", f"Status set to **{names[key]}**. It stays this way after restarts."))

    @commands.command(name="customize", aliases=["customise", "custom"])
    @owner_only()
    async def customize(self, ctx: commands.Context, *, args: str = ""):
        parts = args.split(None, 1)
        try:
            guild, remaining = self._target(ctx, parts[0] if parts else None, parts[1] if len(parts) > 1 else "")
        except ValueError as e:
            return await ctx.send(view=_view("Customize", str(e)))
        if guild is None:
            return await ctx.send(view=_view("Customize", "Run this inside a server, or pass a server ID."))

        sub, _, value = remaining.strip().partition(" ")
        sub, value = sub.lower(), value.strip()
        gname = f"**{guild.name}**"

        try:
            if sub in ("", "help"):
                return await ctx.send(view=_help_view(ctx.prefix))

            if sub in ("name", "nick", "nickname"):
                if not value:
                    return await ctx.send(view=_view("Customize", "Give a name. Example: `customize name Supra`"))
                await self._patch_profile(guild.id, {"nick": value[:32]})
                return await ctx.send(view=_view("Customize", f"Bot name in {gname} is now **{value[:32]}**."))

            if sub in ("avatar", "pfp", "icon"):
                uri = await self._image_data_uri(ctx, value or None)
                await self._patch_profile(guild.id, {"avatar": uri})
                return await ctx.send(view=_view("Customize", f"Bot avatar updated in {gname} only."))

            if sub == "banner":
                uri = await self._image_data_uri(ctx, value or None)
                await self._patch_profile(guild.id, {"banner": uri})
                return await ctx.send(view=_view("Customize", f"Bot banner updated in {gname} only."))

            if sub in ("bio", "about"):
                if not value:
                    return await ctx.send(view=_view("Customize", "Give a bio. Example: `customize bio Security & music`"))
                await self._patch_profile(guild.id, {"bio": value[:190]})
                return await ctx.send(view=_view("Customize", f"Bot bio updated in {gname} only."))

            if sub in ("reset", "default"):
                await self._patch_profile(guild.id, {"nick": None, "avatar": None, "banner": None, "bio": None})
                return await ctx.send(view=_view("Customize", f"{gname} is back to the normal bot look."))

            if sub in ("view", "show", "status"):
                me = guild.me
                return await ctx.send(view=_view("Customize", (
                    f"**Server:** {guild.name}\n"
                    f"**Nickname:** {me.nick or '*default*'}\n"
                    f"**Server avatar:** {'custom' if me.guild_avatar else 'default'}\n"
                    "Other servers are not affected.")))

            await ctx.send(view=_view("Customize", f"Unknown option `{sub}`. Use `{ctx.prefix}ohelp`."))
        except ValueError as e:
            await ctx.send(view=_view("Customize", str(e)))
        except discord.Forbidden:
            await ctx.send(view=_view("Customize", "Discord refused. The bot needs `Change Nickname` in that server."))
        except discord.HTTPException as e:
            await ctx.send(view=_view("Customize", f"Discord rejected the change: `{str(e)[:200]}`"))


async def setup(bot: commands.Bot):
    await bot.add_cog(Owner(bot))
