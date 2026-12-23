"""`profile` - a profile card (banner image + Profile / Bot / Server status)."""
from __future__ import annotations

import io
import time
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
import discord
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFont

from cogs.noprefix import DB_PATH as NP_DB_PATH, LIFETIME_SENTINEL, is_dev, is_lifetime, parse_iso, utcnow
from XEON.emojis import E

import aiosqlite

BLACK = discord.Colour(0x000000)
FONT = str(Path(__file__).resolve().parent.parent / "utils" / "arial.ttf")
W, H = 900, 244
STATUS_COLORS = {
    discord.Status.online: (59, 165, 93),
    discord.Status.idle: (250, 168, 26),
    discord.Status.dnd: (237, 66, 69),
}
OFFLINE_COLOR = (116, 127, 141)


# ───────────────────────── image ─────────────────────────
def _font(size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(FONT, size)
    except Exception:
        return ImageFont.load_default()


def _cover(img: Image.Image, w: int, h: int) -> Image.Image:
    scale = max(w / img.width, h / img.height)
    img = img.resize((int(img.width * scale) + 1, int(img.height * scale) + 1), Image.LANCZOS)
    left, top = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((left, top, left + w, top + h))


def _render_card(
    avatar_bytes: bytes | None,
    banner_bytes: bytes | None,
    accent: tuple[int, int, int] | None,
    name: str,
    handle: str,
    date_text: str,
    status_color: tuple[int, int, int],
) -> io.BytesIO:
    ss = 2  # supersampling for smooth edges
    w, h = W * ss, H * ss

    if banner_bytes:
        try:
            bg = _cover(Image.open(io.BytesIO(banner_bytes)).convert("RGB"), w, h)
        except Exception:
            bg = None
    else:
        bg = None
    if bg is None:
        base = accent or (24, 24, 30)
        bg = Image.new("RGB", (w, h), tuple(int(c * 0.35) for c in base))
    # darken so the text is readable, stronger on the left
    shade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for x in range(w):
        a = int(215 - 95 * (x / w))
        sd.line([(x, 0), (x, h)], fill=(0, 0, 0, a))
    bg = Image.alpha_composite(bg.convert("RGBA"), shade)

    d = ImageDraw.Draw(bg)

    # avatar
    av_size = 150 * ss
    ax, ay = 40 * ss, (H * ss - av_size) // 2
    if avatar_bytes:
        try:
            av = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((av_size, av_size), Image.LANCZOS)
        except Exception:
            av = Image.new("RGBA", (av_size, av_size), (60, 60, 70, 255))
    else:
        av = Image.new("RGBA", (av_size, av_size), (60, 60, 70, 255))
    mask = Image.new("L", (av_size, av_size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, av_size - 1, av_size - 1], fill=255)
    bg.paste(av, (ax, ay), mask)

    # status dot (with a dark ring)
    dot = 38 * ss
    dx, dy = ax + av_size - dot - 4 * ss, ay + av_size - dot - 4 * ss
    ring = 6 * ss
    d.ellipse([dx - ring, dy - ring, dx + dot + ring, dy + dot + ring], fill=(18, 18, 22, 255))
    d.ellipse([dx, dy, dx + dot, dy + dot], fill=status_color + (255,))

    # texts
    tx = ax + av_size + 40 * ss
    name_font, handle_font, date_font = _font(44 * ss), _font(26 * ss), _font(20 * ss)
    while d.textlength(name, font=name_font) > (w - tx - 40 * ss) and len(name) > 3:
        name = name[:-2] + "…" if not name.endswith("…") else name[:-2] + "…"
    d.text((tx, 78 * ss), name, font=name_font, fill=(255, 255, 255, 255), stroke_width=ss, stroke_fill=(255, 255, 255, 255))
    d.text((tx, 78 * ss + 56 * ss), handle, font=handle_font, fill=(190, 190, 198, 255))
    dw = d.textlength(date_text, font=date_font)
    d.text((w - 28 * ss - dw, h - 24 * ss - 22 * ss), date_text, font=date_font, fill=(255, 255, 255, 255))

    # rounded corners
    bg = bg.resize((W, H), Image.LANCZOS)
    corner = Image.new("L", (W * 2, H * 2), 0)
    ImageDraw.Draw(corner).rounded_rectangle([0, 0, W * 2 - 1, H * 2 - 1], radius=56, fill=255)
    corner = corner.resize((W, H), Image.LANCZOS)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.paste(bg, (0, 0), corner)

    buf = io.BytesIO()
    out.save(buf, "PNG")
    buf.seek(0)
    return buf


async def _read(session: aiohttp.ClientSession, asset: discord.Asset | None) -> bytes | None:
    if asset is None:
        return None
    try:
        async with session.get(asset.replace(size=512, static_format="png").url) as r:
            return await r.read() if r.status == 200 else None
    except Exception:
        return None


# ───────────────────────── helpers ─────────────────────────
def _quote(lines: list[str]) -> str:
    return "\n".join(f"> {line}" for line in lines)


def _section(title: str) -> str:
    return f"{E['HEAD_ARROW']} __**{title}**__"


def _custom_status(member: discord.Member) -> str:
    for act in member.activities:
        if isinstance(act, discord.CustomActivity):
            parts = []
            if act.emoji:
                parts.append(str(act.emoji))
            if act.name:
                parts.append(act.name)
            if parts:
                return " ".join(parts)
    return "No status set"


def _nitro_guess(member: discord.Member, banner: discord.Asset | None) -> bool:
    """Discord does not tell bots who has Nitro, so this is an estimate from Nitro-only perks."""
    try:
        if member.display_avatar.is_animated() or member.avatar and member.avatar.is_animated():
            return True
        if banner is not None or member.guild_avatar is not None or member.premium_since is not None:
            return True
    except Exception:
        pass
    return False


async def _noprefix_active(user_id: int) -> bool:
    try:
        async with aiosqlite.connect(str(NP_DB_PATH)) as db:
            async with db.execute("SELECT plan, expires FROM noprefix WHERE user_id = ?", (user_id,)) as cur:
                row = await cur.fetchone()
    except Exception:
        return False
    if not row:
        return False
    plan, expires = row
    if is_lifetime(plan) or expires == LIFETIME_SENTINEL:
        return True
    try:
        return parse_iso(expires) > utcnow()
    except Exception:
        return False


class Profile(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="profile", aliases=["pf", "myprofile"])
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def profile(self, ctx: commands.Context, member: discord.Member = None):
        member = member or ctx.author
        async with ctx.typing():
            try:
                fetched = await self.bot.fetch_user(member.id)
            except Exception:
                fetched = None
            banner = getattr(fetched, "banner", None)
            accent = fetched.accent_colour.to_rgb() if fetched and fetched.accent_colour else None

            async with aiohttp.ClientSession() as session:
                avatar_bytes = await _read(session, member.display_avatar)
                banner_bytes = await _read(session, banner)

            created = member.created_at
            date_text = f"{created.strftime('%B')} {created.day}, {created.year}"
            card = await self.bot.loop.run_in_executor(
                None,
                _render_card,
                avatar_bytes,
                banner_bytes,
                accent,
                member.display_name,
                f"@{member.name}",
                date_text,
                STATUS_COLORS.get(member.status, OFFLINE_COLOR),
            )

            premium_cog = self.bot.get_cog("Premium")
            try:
                premium = bool(premium_cog and await premium_cog.is_premium(ctx.guild.id))
            except Exception:
                premium = False
            noprefix = await _noprefix_active(member.id)

        created_ts = int(created.timestamp())
        joined_ts = int(member.joined_at.timestamp()) if member.joined_at else None
        top_role = member.top_role
        role_text = top_role.mention if top_role != ctx.guild.default_role else "None"
        bot_status = "Bot Developer" if is_dev(member.id) else "Bot User"

        profile_lines = [
            f"Username: {member.mention}",
            f"Status: {_custom_status(member)}",
            f"Nitro: {'Yes' if _nitro_guess(member, banner) else 'No'}",
            f"Profile Age: <t:{created_ts}:f> (<t:{created_ts}:R>)",
        ]
        bot_lines = [
            f"No Prefix: {E['TOGGLE_ON'] if noprefix else E['TOGGLE_OFF']}",
            f"Premium: {'Active' if premium else 'Inactive'}",
            f"Status: {bot_status}",
        ]
        server_lines = [
            f"Server Name: **{ctx.guild.name}**",
            f"User Role: {role_text}",
            f"Server Joined: <t:{joined_ts}:f> (<t:{joined_ts}:R>)" if joined_ts else "Server Joined: Unknown",
        ]

        container = discord.ui.Container(accent_color=BLACK)
        container.add_item(discord.ui.MediaGallery(discord.MediaGalleryItem(media="attachment://profile.png")))
        for title, lines in (
            ("Profile Status", profile_lines),
            ("Bot Status", bot_lines),
            ("Server Status", server_lines),
        ):
            container.add_item(discord.ui.Separator())
            container.add_item(discord.ui.TextDisplay(f"{_section(title)}\n{_quote(lines)}"))
        container.add_item(discord.ui.Separator())

        view = discord.ui.LayoutView(timeout=None)
        view.add_item(container)
        await ctx.send(
            view=view,
            file=discord.File(card, filename="profile.png"),
            allowed_mentions=discord.AllowedMentions.none(),
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(Profile(bot))
