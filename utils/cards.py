"""Pillow image cards (goodbye card)."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_DIR = Path(__file__).resolve().parent / "fonts"
W, H = 960, 470
RED = (232, 70, 52)


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    for path in (FONT_DIR / name, Path(__file__).resolve().parent / "arial.ttf"):
        try:
            return ImageFont.truetype(str(path), size)
        except Exception:
            continue
    return ImageFont.load_default()


def _fit(draw: ImageDraw.ImageDraw, text: str, font_name: str, size: int, max_w: int):
    font = _font(font_name, size)
    while draw.textlength(text, font=font) > max_w and size > 16:
        size -= 2
        font = _font(font_name, size)
    return font


def _centered(draw, y, text, font, fill):
    w = draw.textlength(text, font=font)
    draw.text(((W - w) / 2, y), text, font=font, fill=fill)


def render_goodbye_card(avatar_bytes: bytes | None, name: str, server: str, member_text: str) -> io.BytesIO:
    ss = 2
    w, h = W * ss, H * ss
    bg = Image.new("RGBA", (w, h), (13, 16, 36, 255))
    # soft red glows
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([-w * 0.1, -h * 0.2, w * 0.35, h * 0.7], fill=(150, 40, 40, 120))
    gd.ellipse([w * 0.7, h * 0.4, w * 1.1, h * 1.1], fill=(120, 30, 40, 90))
    bg = Image.alpha_composite(bg, glow.filter(ImageFilter.GaussianBlur(120 * ss // 2)))
    d = ImageDraw.Draw(bg)

    # avatar with a red glow ring
    av_size = 170 * ss
    ax, ay = (w - av_size) // 2, 36 * ss
    ring = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse([ax - 14 * ss, ay - 14 * ss, ax + av_size + 14 * ss, ay + av_size + 14 * ss], fill=RED + (200,))
    bg = Image.alpha_composite(bg, ring.filter(ImageFilter.GaussianBlur(10 * ss)))
    d = ImageDraw.Draw(bg)
    d.ellipse([ax - 6 * ss, ay - 6 * ss, ax + av_size + 6 * ss, ay + av_size + 6 * ss], fill=RED + (255,))
    try:
        av = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((av_size, av_size), Image.LANCZOS)
    except Exception:
        av = Image.new("RGBA", (av_size, av_size), (60, 60, 70, 255))
    mask = Image.new("L", (av_size, av_size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, av_size - 1, av_size - 1], fill=255)
    bg.paste(av, (ax, ay), mask)
    d = ImageDraw.Draw(bg)

    # texts (drawn on a 2x canvas, so sizes are doubled)
    _c = lambda y, t, f, fill: d.text(((w - d.textlength(t, font=f)) / 2, y), t, font=f, fill=fill)
    _c(228 * ss, "GOODBYE", _font("Poppins-Bold.ttf", 54 * ss), (255, 255, 255, 255))
    name_font = _fit(d, name, "Poppins-Bold.ttf", 44 * ss, w - 160 * ss)
    _c(290 * ss, name, name_font, RED + (255,))
    sub_font = _fit(d, f"Welcome to {server}", "Poppins-Medium.ttf", 24 * ss, w - 160 * ss)
    _c(344 * ss, f"Welcome to {server}", sub_font, (170, 176, 190, 255))

    # member pill
    pill_font = _font("DejaVuSansMono-Bold.ttf", 21 * ss)
    tw = d.textlength(member_text, font=pill_font)
    pw, ph = tw + 44 * ss, 40 * ss
    px, py = (w - pw) / 2, 396 * ss
    d.rounded_rectangle([px, py, px + pw, py + ph], radius=ph / 2, fill=(18, 22, 44, 255), outline=(170, 176, 190, 255), width=2 * ss)
    d.text((px + 22 * ss, py + ph / 2 - 13 * ss), member_text, font=pill_font, fill=(225, 228, 238, 255))

    # red rounded border
    bg = bg.resize((W, H), Image.LANCZOS)
    border = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))
    bd = ImageDraw.Draw(border)
    bd.rounded_rectangle([0, 0, W * 2 - 1, H * 2 - 1], radius=64, outline=RED + (255,), width=8)
    border = border.resize((W, H), Image.LANCZOS)
    bg = Image.alpha_composite(bg, border)
    mask = Image.new("L", (W * 2, H * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W * 2 - 1, H * 2 - 1], radius=64, fill=255)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.paste(bg, (0, 0), mask.resize((W, H), Image.LANCZOS))
    buf = io.BytesIO()
    out.save(buf, "PNG")
    buf.seek(0)
    return buf
