"""AutoPost - posts a fresh PFP image into a channel on a timer.

Ported from the ZyroX bot's ``autopost`` system.  Each (server, category) pair is
bound to one channel; every ``POST_INTERVAL`` seconds the bot posts one image from
that category.  Images never repeat until the whole category has been used.

Image lists live in ``assets/pfps/<file>.json`` (``{"urls": [...]}`` or a plain
list).  To add a new category (for example ``banner``), drop a JSON file in that
folder and add one line to ``CATEGORIES`` below.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
from pathlib import Path

import aiosqlite
import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

from XEON.emojis import E

LOGGER = logging.getLogger(__name__)

DB_PATH = Path("db/autopost.db")
ASSETS_DIR = Path("assets/pfps")
ACCENT = discord.Colour(0x000000)
POST_INTERVAL = 45  # seconds, same as ZyroX

# category -> json file.  "random" picks a random real category on every post.
CATEGORIES: dict[str, str] = {
    "female": "female.json",
    "male": "males.json",
    "anime": "anime.json",
    "random": "random.json",
}
REAL_CATEGORIES = ("female", "male", "anime")
_CHOICES = [app_commands.Choice(name=name.title(), value=name) for name in CATEGORIES]


# ───────────────────────────── storage ─────────────────────────────
async def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS autopost (
                guild_id   INTEGER NOT NULL,
                category   TEXT    NOT NULL,
                channel_id INTEGER NOT NULL,
                PRIMARY KEY (guild_id, category)
            )
            """
        )
        await db.commit()


async def _get_all() -> list[tuple[int, str, int]]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute("SELECT guild_id, category, channel_id FROM autopost") as cur:
            return await cur.fetchall()


async def _get_guild(guild_id: int) -> list[tuple[str, int]]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT category, channel_id FROM autopost WHERE guild_id=? ORDER BY category",
            (guild_id,),
        ) as cur:
            return await cur.fetchall()


async def _set(guild_id: int, category: str, channel_id: int) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "INSERT INTO autopost (guild_id, category, channel_id) VALUES (?,?,?) "
            "ON CONFLICT(guild_id, category) DO UPDATE SET channel_id=excluded.channel_id",
            (guild_id, category, channel_id),
        )
        await db.commit()


async def _delete(guild_id: int, category: str) -> bool:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cur = await db.execute(
            "DELETE FROM autopost WHERE guild_id=? AND category=?", (guild_id, category)
        )
        await db.commit()
        return cur.rowcount > 0


async def _delete_guild(guild_id: int) -> int:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cur = await db.execute("DELETE FROM autopost WHERE guild_id=?", (guild_id,))
        await db.commit()
        return cur.rowcount


# ───────────────────────────── image source ─────────────────────────────
_url_cache: dict[str, list[str]] = {}


def _load_urls(category: str) -> list[str]:
    if category in _url_cache:
        return _url_cache[category]
    urls: list[str] = []
    filename = CATEGORIES.get(category)
    if filename:
        try:
            data = json.loads((ASSETS_DIR / filename).read_text(encoding="utf-8"))
            raw = data if isinstance(data, list) else data.get("urls", [])
            urls = [u for u in raw if isinstance(u, str) and u.startswith("http")]
        except Exception as err:
            LOGGER.error("[Autopost] could not load %s: %s", filename, err)
    _url_cache[category] = urls
    return urls


# ───────────────────────────── UI helpers ─────────────────────────────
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


def _image_view(url: str) -> ui.LayoutView:
    view = ui.LayoutView(timeout=None)
    container = ui.Container(accent_color=ACCENT)
    container.add_item(ui.MediaGallery(discord.MediaGalleryItem(media=url)))
    view.add_item(container)
    return view


# ───────────────────────────── cog ─────────────────────────────
class Autopost(commands.Cog):
    """Automatically post PFP images to channels."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._queues: dict[tuple[int, str], list[str]] = {}
        self._seen: dict[tuple[int, str], set[str]] = {}

    async def cog_load(self) -> None:
        await init_db()
        for category in CATEGORIES:
            _load_urls(category)
        self.post_loop.start()

    async def cog_unload(self) -> None:
        self.post_loop.cancel()

    # ── posting ──
    def _next_url(self, key: tuple[int, str], category: str) -> str | None:
        queue = self._queues.get(key)
        if not queue:
            real = random.choice(REAL_CATEGORIES) if category == "random" else category
            urls = list(_load_urls(real))
            if not urls:
                return None
            random.shuffle(urls)
            seen = self._seen.setdefault(key, set())
            fresh = [u for u in urls if u not in seen]
            if not fresh:  # whole category used -> start over
                seen.clear()
                fresh = urls
            queue = self._queues[key] = fresh
        url = queue.pop(0)
        self._seen.setdefault(key, set()).add(url)
        return url

    def _reset_state(self, guild_id: int, category: str | None = None) -> None:
        for store in (self._queues, self._seen):
            for key in [k for k in store if k[0] == guild_id and (category is None or k[1] == category)]:
                store.pop(key, None)

    async def _post_one(self, guild_id: int, category: str, channel_id: int) -> None:
        guild = self.bot.get_guild(guild_id)
        if guild is None:
            return
        channel = guild.get_channel(channel_id)
        if channel is None or not isinstance(channel, discord.abc.Messageable):
            return
        me = guild.me
        if me is None or not channel.permissions_for(me).send_messages:
            return
        url = self._next_url((guild_id, category), category)
        if url is None:
            return
        try:
            await channel.send(view=_image_view(url))
        except discord.Forbidden:
            pass
        except discord.HTTPException as err:
            LOGGER.warning("[Autopost] send failed (%s/%s): %s", guild_id, category, err)

    @tasks.loop(seconds=POST_INTERVAL)
    async def post_loop(self) -> None:
        try:
            rows = await _get_all()
        except Exception:
            LOGGER.exception("[Autopost] could not read configs")
            return
        results = await asyncio.gather(
            *(self._post_one(g, c, ch) for g, c, ch in rows), return_exceptions=True
        )
        for result in results:
            if isinstance(result, Exception):
                LOGGER.error("[Autopost] post error: %r", result)

    @post_loop.before_loop
    async def _before_post_loop(self) -> None:
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild) -> None:
        await _delete_guild(guild.id)
        self._reset_state(guild.id)

    # ── commands ──
    async def _usage(self, ctx: commands.Context):
        from utils.cmd_help import cmd_usage_view
        view = cmd_usage_view(ctx.prefix or "/", "autopost")
        if view is not None:
            return await ctx.send(view=view)
        await ctx.send(view=_err("Usage: `autopost add <category> <#channel>` / `autopost remove <category>`"))

    @commands.hybrid_group(
        name="autopost",
        aliases=["ap"],
        invoke_without_command=True,
        description="Automatically post images to channels every minute",
    )
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def autopost(self, ctx: commands.Context):
        try:
            from utils.category_help import send_category_help
            if await send_category_help(ctx, "autopost", self.bot):
                return
        except Exception:
            pass
        p = ctx.prefix
        await ctx.send(view=_view(
            f"`{p}autopost add <category> <#channel>` — start auto-posting\n"
            f"`{p}autopost remove <category>` — stop a category\n"
            f"`{p}autopost list` — show active autoposts\n"
            f"`{p}autopost reset` — remove all autoposts\n"
            f"-# Categories: {', '.join(f'`{c}`' for c in CATEGORIES)}",
            title=f"{E['AUTOPOST']} Autopost",
        ))

    @autopost.command(name="add", description="Add a category to auto-post in a channel")
    @app_commands.describe(category="Category of images to post", channel="Channel to post images in")
    @app_commands.choices(category=_CHOICES)
    @commands.has_permissions(manage_guild=True)
    async def add(self, ctx: commands.Context, category: str | None = None, channel: discord.TextChannel | None = None):
        if category is None or channel is None:
            return await self._usage(ctx)
        category = category.lower()
        if category not in CATEGORIES:
            return await ctx.send(view=_err(
                "Invalid category! Choose from: " + ", ".join(f"`{c}`" for c in CATEGORIES)
            ))
        if not _load_urls(category):
            return await ctx.send(view=_err(f"No images found for `{category}` (check `assets/pfps`)."))
        perms = channel.permissions_for(ctx.guild.me)
        if not (perms.view_channel and perms.send_messages):
            return await ctx.send(view=_err(f"I can't send messages in {channel.mention}."))
        await _set(ctx.guild.id, category, channel.id)
        self._reset_state(ctx.guild.id, category)
        await ctx.send(view=_view(
            f"**Category:** {category}\n**Channel:** {channel.mention}",
            f"-# Posting 1 image every {POST_INTERVAL} seconds",
            title=f"{E['AUTOPOST']} Autopost Added",
        ))

    @autopost.command(name="remove", description="Stop auto-posting a category")
    @app_commands.describe(category="Category to remove")
    @app_commands.choices(category=_CHOICES)
    @commands.has_permissions(manage_guild=True)
    async def remove(self, ctx: commands.Context, category: str | None = None):
        if category is None:
            return await self._usage(ctx)
        category = category.lower()
        if category not in CATEGORIES:
            return await ctx.send(view=_err(
                "Invalid category! Choose from: " + ", ".join(f"`{c}`" for c in CATEGORIES)
            ))
        if not await _delete(ctx.guild.id, category):
            return await ctx.send(view=_err(f"No autopost found for **{category}** in this server."))
        self._reset_state(ctx.guild.id, category)
        await ctx.send(view=_view(
            f"**Category:** {category}\n-# No longer posting images",
            title=f"{E['SUCCESS']} Autopost Removed",
        ))

    @autopost.command(name="list", aliases=["show"], description="Show active autoposts")
    @commands.has_permissions(manage_guild=True)
    async def list_(self, ctx: commands.Context):
        rows = await _get_guild(ctx.guild.id)
        if not rows:
            return await ctx.send(view=_err("No autoposts are set up in this server."))
        lines = [f"{E['DOT']} **{category}** → <#{channel_id}>" for category, channel_id in rows]
        await ctx.send(view=_view("\n".join(lines), title=f"{E['AUTOPOST']} Active Autoposts"))

    @autopost.command(name="reset", description="Remove all autopost channels for this server")
    @commands.has_permissions(manage_guild=True)
    async def reset(self, ctx: commands.Context):
        count = await _delete_guild(ctx.guild.id)
        self._reset_state(ctx.guild.id)
        if not count:
            return await ctx.send(view=_err("No autoposts are set up in this server."))
        await ctx.send(view=_view(
            f"Removed **{count}** autopost(s).",
            title=f"{E['SUCCESS']} Autopost Reset",
        ))


async def setup(bot: commands.Bot):
    await bot.add_cog(Autopost(bot))
