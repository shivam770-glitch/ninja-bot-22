"""Community review system.

    &review setup #channel     - choose where reviews are posted and post the "Share Your Voice" panel
    &review panel [#channel]   - post another panel
    &review stats              - average score and total reviews
    &review remove <id>        - delete a review (Manage Server)
    &review disable            - turn the system off

Members press "Add Your Voice" (on the panel or on any review card), fill the "Craft Your Review"
form (score, category, message) and the review is posted as a card in the review channel.
"""
from __future__ import annotations

import json
import os
import time

import discord
from discord import ui
from discord.ext import commands

from utils.config import BOT_NAME, OWNER_IDS
from XEON.emojis import E as _EMGR

DATA_FILE = "data/reviews.json"
BUTTON_ID = "supra:review:add"
COOLDOWN_SECONDS = 600          # one review per member every 10 minutes
MAX_TEXT = 1000

SCORES = [
    (5, "5 - Outstanding"), (4, "4 - Great"), (3, "3 - Good"), (2, "2 - Could be better"), (1, "1 - Poor"),
]
LANES = [
    ("General", "💬"), ("Support", "🛟"), ("Community", "👥"), ("Features", "✨"),
    ("Security", "🛡️"), ("Music", "🎵"), ("Staff", "⭐"), ("Other", "📌"),
]


def stars(score: int) -> str:
    return "★" * score + "☆" * (5 - score)


# ───────────────────────── storage ─────────────────────────
def _load() -> dict:
    try:
        if os.path.exists(DATA_FILE):
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        print(f"[review] load error: {e}")
    return {}


def _save(data: dict):
    try:
        os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
        tmp = DATA_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, DATA_FILE)
    except Exception as e:
        print(f"[review] save error: {e}")


# ───────────────────────── UI ─────────────────────────
class VoiceRow(ui.ActionRow):
    @ui.button(label="Add Your Voice", style=discord.ButtonStyle.success, custom_id=BUTTON_ID, emoji="💬")
    async def add_voice(self, interaction: discord.Interaction, button: ui.Button):
        cog: Review | None = interaction.client.get_cog("Review")
        if cog is None or interaction.guild is None:
            return await interaction.response.send_message("Reviews are not available here.", ephemeral=True)
        cfg = cog.cfg(interaction.guild.id)
        if not cfg.get("channel"):
            return await interaction.response.send_message("Reviews are not set up in this server yet.", ephemeral=True)
        wait = cog.cooldown_left(interaction.guild.id, interaction.user.id)
        if wait > 0:
            return await interaction.response.send_message(
                f"You can post another review in **{int(wait // 60) + 1} min**.", ephemeral=True)
        await interaction.response.send_modal(ReviewModal(cog))


def _card_view(body: list, *, with_button: bool = True) -> ui.LayoutView:
    view = ui.LayoutView(timeout=None)
    items = list(body)
    if with_button:
        items.append(ui.Separator())
        items.append(VoiceRow())
    view.add_item(ui.Container(*items))
    return view


class ReviewModal(ui.Modal, title="Craft Your Review"):
    def __init__(self, cog: "Review"):
        super().__init__()
        self.cog = cog
        self.score = ui.Select(
            placeholder="Choose your score",
            options=[discord.SelectOption(label=label, value=str(v), description=stars(v)) for v, label in SCORES],
        )
        self.lane = ui.Select(
            placeholder="Pick the vibe",
            options=[discord.SelectOption(label=name, value=name, emoji=emo) for name, emo in LANES],
        )
        self.text = ui.TextInput(
            style=discord.TextStyle.paragraph, max_length=MAX_TEXT, min_length=3,
            placeholder="Example: The support was fast, clear, and made everything feel premium.",
        )
        self.add_item(ui.Label(text="Experience score", component=self.score))
        self.add_item(ui.Label(text="Review category", component=self.lane))
        self.add_item(ui.Label(text="What should we remember?", component=self.text))

    async def on_submit(self, interaction: discord.Interaction):
        await self.cog.publish(
            interaction,
            score=int(self.score.values[0]),
            lane=self.lane.values[0],
            text=self.text.value.strip(),
        )

    async def on_error(self, interaction: discord.Interaction, error: Exception):
        print(f"[review] modal error: {error}")
        if not interaction.response.is_done():
            await interaction.response.send_message("Something went wrong while posting your review.", ephemeral=True)


# ───────────────────────── cog ─────────────────────────
class Review(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.data: dict = _load()
        self.last: dict[tuple[int, int], float] = {}

    async def cog_load(self):
        self.bot.add_view(_card_view([ui.TextDisplay("review")]))      # keep the button alive after restarts

    # ── data helpers ──
    def cfg(self, guild_id: int) -> dict:
        g = self.data.setdefault(str(guild_id), {})
        g.setdefault("channel", None)
        g.setdefault("next_id", 1)
        g.setdefault("reviews", [])
        return g

    def cooldown_left(self, guild_id: int, user_id: int) -> float:
        return COOLDOWN_SECONDS - (time.time() - self.last.get((guild_id, user_id), 0))

    @staticmethod
    def _can_manage(ctx: commands.Context) -> bool:
        return ctx.author.id in OWNER_IDS or ctx.author.guild_permissions.manage_guild

    # ── posting ──
    def _review_card(self, guild: discord.Guild, member: discord.abc.User, rid: int,
                     score: int, lane: str, text: str, ts: int) -> ui.LayoutView:
        quote = "\n".join(f"> {line}" if line.strip() else ">" for line in f'"{text}"'.splitlines())
        header = ui.Section(
            ui.TextDisplay(f"## {_EMGR['CAT_REVIEW']}  New Community Review"),
            ui.TextDisplay(quote),
            ui.TextDisplay(f"-# A fresh member highlight for the {guild.name} community."),
            accessory=ui.Thumbnail(media=discord.UnfurledMediaItem(url=member.display_avatar.url),
                                   description=member.display_name),
        )
        details = ui.TextDisplay(
            f"**Experience Score:** {stars(score)}  **{score} / 5**\n\n"
            f"**Reviewed by:** {member.display_name} | {member.mention}\n"
            f"Member ID: `{member.id}`\n"
            f"Review Lane: {lane}\n"
            f"Published <t:{ts}:F>"
        )
        footer = ui.TextDisplay(f"-# Review #{rid} • {BOT_NAME}")
        return _card_view([header, ui.Separator(), details, footer])

    async def publish(self, interaction: discord.Interaction, *, score: int, lane: str, text: str):
        guild = interaction.guild
        cfg = self.cfg(guild.id)
        channel = guild.get_channel(cfg["channel"] or 0)
        if channel is None:
            return await interaction.response.send_message("The review channel no longer exists. Ask an admin to run `review setup`.", ephemeral=True)
        wait = self.cooldown_left(guild.id, interaction.user.id)
        if wait > 0:
            return await interaction.response.send_message(f"Please wait **{int(wait // 60) + 1} min** before another review.", ephemeral=True)

        rid = cfg["next_id"]
        ts = int(time.time())
        view = self._review_card(guild, interaction.user, rid, score, lane, text, ts)
        try:
            msg = await channel.send(view=view, allowed_mentions=discord.AllowedMentions.none())
        except discord.Forbidden:
            return await interaction.response.send_message("I cannot send messages in the review channel.", ephemeral=True)
        except discord.HTTPException as e:
            return await interaction.response.send_message(f"Could not post your review: `{str(e)[:150]}`", ephemeral=True)

        cfg["next_id"] = rid + 1
        cfg["reviews"].append({"id": rid, "user": interaction.user.id, "score": score, "lane": lane,
                               "text": text, "ts": ts, "message": msg.id})
        _save(self.data)
        self.last[(guild.id, interaction.user.id)] = time.time()
        await interaction.response.send_message(f"Thanks! Your review was posted: {msg.jump_url}", ephemeral=True)

    def _panel(self, guild: discord.Guild) -> ui.LayoutView:
        return _card_view([
            ui.TextDisplay(f"## {_EMGR['CAT_REVIEW']}  Share Your Voice"),
            ui.TextDisplay(f"Tell us how your experience in **{guild.name}** has been. "
                           "Pick a score, choose a category and write a few words - it takes under a minute."),
        ])

    # ── commands ──
    @commands.group(name="review", aliases=["reviews", "feedback"], invoke_without_command=True)
    @commands.guild_only()
    async def review(self, ctx: commands.Context):
        p = ctx.prefix
        await ctx.send(
            "**Review System**\n"
            f"`{p}review setup #channel` - set the review channel and post the panel\n"
            f"`{p}review panel [#channel]` - post another \"Add Your Voice\" panel\n"
            f"`{p}review stats` - average score and total reviews\n"
            f"`{p}review remove <id>` - delete a review\n"
            f"`{p}review disable` - turn reviews off\n"
            "Members use the **Add Your Voice** button to leave a review.")

    @review.command(name="setup", aliases=["channel", "set"])
    async def review_setup(self, ctx: commands.Context, channel: discord.TextChannel = None):
        if not self._can_manage(ctx):
            return await ctx.send("You need the `Manage Server` permission.")
        channel = channel or ctx.channel
        perms = channel.permissions_for(ctx.guild.me)
        if not (perms.view_channel and perms.send_messages):
            return await ctx.send(f"I need `Send Messages` in {channel.mention}.")
        self.cfg(ctx.guild.id)["channel"] = channel.id
        _save(self.data)
        await channel.send(view=self._panel(ctx.guild), allowed_mentions=discord.AllowedMentions.none())
        await ctx.send(f"Reviews will be posted in {channel.mention}. The panel was posted there.")

    @review.command(name="panel")
    async def review_panel(self, ctx: commands.Context, channel: discord.TextChannel = None):
        if not self._can_manage(ctx):
            return await ctx.send("You need the `Manage Server` permission.")
        if not self.cfg(ctx.guild.id)["channel"]:
            return await ctx.send(f"Run `{ctx.prefix}review setup #channel` first.")
        channel = channel or ctx.channel
        try:
            await channel.send(view=self._panel(ctx.guild), allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            return await ctx.send(f"I cannot send messages in {channel.mention}.")
        if channel != ctx.channel:
            await ctx.send(f"Panel posted in {channel.mention}.")

    @review.command(name="stats")
    async def review_stats(self, ctx: commands.Context):
        reviews = self.cfg(ctx.guild.id)["reviews"]
        if not reviews:
            return await ctx.send("No reviews yet.")
        avg = sum(r["score"] for r in reviews) / len(reviews)
        dist = "\n".join(f"{n}★ - {sum(1 for r in reviews if r['score'] == n)}" for n in range(5, 0, -1))
        await ctx.send(f"**Reviews:** {len(reviews)}\n**Average:** {avg:.2f} / 5  {stars(round(avg))}\n{dist}")

    @review.command(name="remove", aliases=["delete"])
    async def review_remove(self, ctx: commands.Context, review_id: int):
        if not self._can_manage(ctx):
            return await ctx.send("You need the `Manage Server` permission.")
        cfg = self.cfg(ctx.guild.id)
        item = next((r for r in cfg["reviews"] if r["id"] == review_id), None)
        if not item:
            return await ctx.send("No review with that ID.")
        cfg["reviews"].remove(item)
        _save(self.data)
        ch = ctx.guild.get_channel(cfg["channel"] or 0)
        if ch:
            try:
                await (await ch.fetch_message(item["message"])).delete()
            except discord.HTTPException:
                pass
        await ctx.send(f"Review #{review_id} removed.")

    @review.command(name="disable", aliases=["off"])
    async def review_disable(self, ctx: commands.Context):
        if not self._can_manage(ctx):
            return await ctx.send("You need the `Manage Server` permission.")
        self.cfg(ctx.guild.id)["channel"] = None
        _save(self.data)
        await ctx.send("Reviews are turned off. Existing reviews were kept.")


async def setup(bot: commands.Bot):
    await bot.add_cog(Review(bot))
