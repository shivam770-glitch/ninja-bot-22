"""Fun commands: reaction GIF actions, small utilities and mini-games.

Actions  : 38 reaction-GIF commands (kill, hug, slap, dance ...), see utils/actions.py
Fun      : wasted, 8ball, meme, joke, call, post
Games    : coinflip, dice, rps, numberguess (+ stop), trivia, slots, fasttype

GIFs / memes / trivia come from free public APIs. Every command has a built-in
fallback, so nothing breaks when an API is down.
"""
from __future__ import annotations

import asyncio
from collections import deque
import html
import io
import random
import re
import time
from pathlib import Path

import aiohttp
import discord
from discord.ext import commands
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

from XEON.emojis import E
from utils.actions import ACTIONS

ACCENT = discord.Color(0xFF5A1F)
FONT_PATH = Path(__file__).resolve().parent.parent / "utils" / "fonts" / "Poppins-Bold.ttf"
NO_PING = discord.AllowedMentions.none()
ZERO_WIDTH = "​"

# ───────────────────────────── action commands ─────────────────────────────
# The action table (kill, hug, slap, dance ...) lives in utils/actions.py.
NEKOS_API = "https://nekos.best/api/v2"
WAIFU_API = "https://api.waifu.pics"
GIF_POOL_SIZE = 10       # GIFs fetched per request
GIF_POOL_LOW = 3         # refill in the background below this many


def _make_action_command(action: str, required: bool):
    """Build one reaction-GIF command from the ACTIONS table."""
    if required:
        async def callback(self, ctx: commands.Context, member: discord.Member):
            await self._action(ctx, action, member)
    else:
        async def callback(self, ctx: commands.Context, member: discord.Member = None):
            await self._action(ctx, action, member)
    callback.__name__ = action
    callback.__qualname__ = f"Fun.{action}"
    callback = commands.cooldown(1, 3, commands.BucketType.user)(callback)
    callback = commands.guild_only()(callback)
    return commands.command(name=action, help=ACTIONS[action].desc)(callback)


EIGHT_BALL = [
    "It is certain.", "It is decidedly so.", "Without a doubt.", "Yes, definitely.",
    "You may rely on it.", "As I see it, yes.", "Most likely.", "Outlook good.",
    "Yes.", "Signs point to yes.", "Reply hazy, try again.", "Ask again later.",
    "Better not tell you now.", "Cannot predict now.", "Concentrate and ask again.",
    "Don't count on it.", "My reply is no.", "My sources say no.",
    "Outlook not so good.", "Very doubtful.",
]

FALLBACK_JOKES = [
    ("Why don't programmers like nature?", "It has too many bugs."),
    ("Why did the scarecrow win an award?", "Because he was outstanding in his field."),
    ("What do you call fake spaghetti?", "An impasta."),
    ("Why can't you trust atoms?", "They make up everything."),
    ("What did the ocean say to the beach?", "Nothing, it just waved."),
    ("Why did the computer go to the doctor?", "It had a virus."),
    ("What's a skeleton's least favorite room?", "The living room."),
    ("Why don't eggs tell jokes?", "They'd crack each other up."),
    ("How does a penguin build its house?", "Igloos it together."),
    ("Why was the math book sad?", "It had too many problems."),
]

CALL_RESULTS = [
    ("picked up the call", "📞 **{m}** picked up! *\"Hello? Who is this?\"*"),
    ("picked up the call", "📞 **{m}** picked up and said *\"Bhai kaun?\"*"),
    ("declined", "📵 **{m}** declined your call."),
    ("busy", "⛔ **{m}** is busy right now. Try again later."),
    ("unreachable", "📴 The number you have dialed is currently switched off."),
    ("voicemail", "📼 **{m}** didn't answer. You were sent to voicemail."),
]

TYPE_SENTENCES = [
    "The quick brown fox jumps over the lazy dog.",
    "Pack my box with five dozen liquor jugs.",
    "Discord bots make every server a little more fun.",
    "Practice makes progress, so keep typing every day.",
    "Never gonna give you up, never gonna let you down.",
    "A journey of a thousand miles begins with a single step.",
    "Fast fingers win the race but accuracy wins the game.",
    "Sphinx of black quartz, judge my vow.",
    "How vexingly quick daft zebras jump.",
    "Supra keeps your server safe while you have fun.",
]

TRIVIA_FALLBACK = [
    ("What is the capital of Japan?", "Tokyo", ["Seoul", "Beijing", "Bangkok"]),
    ("Which planet is known as the Red Planet?", "Mars", ["Venus", "Jupiter", "Mercury"]),
    ("How many continents are there on Earth?", "7", ["5", "6", "8"]),
    ("Who wrote 'Romeo and Juliet'?", "William Shakespeare", ["Charles Dickens", "Mark Twain", "Jane Austen"]),
    ("What is the largest ocean on Earth?", "Pacific Ocean", ["Atlantic Ocean", "Indian Ocean", "Arctic Ocean"]),
    ("What is H2O commonly known as?", "Water", ["Salt", "Hydrogen", "Oxygen"]),
    ("Which language is used to style web pages?", "CSS", ["Python", "SQL", "C++"]),
    ("How many sides does a hexagon have?", "6", ["5", "7", "8"]),
    ("What is the fastest land animal?", "Cheetah", ["Lion", "Horse", "Leopard"]),
    ("Which gas do plants absorb from the air?", "Carbon dioxide", ["Oxygen", "Nitrogen", "Helium"]),
    ("In which country is the Taj Mahal?", "India", ["Pakistan", "Nepal", "Bangladesh"]),
    ("What is the hardest natural substance?", "Diamond", ["Gold", "Iron", "Quartz"]),
]

SLOT_SYMBOLS = ["🍒", "🍋", "🍇", "🔔", "⭐", "💎", "7️⃣"]
RPS_EMOJI = {"rock": "🪨", "paper": "📄", "scissors": "✂️"}
RPS_BEATS = {"rock": "scissors", "paper": "rock", "scissors": "paper"}
NUMBERGUESS_LIMIT = 300  # seconds


def _embed(title: str, description: str = "", *, color: discord.Color | None = None) -> discord.Embed:
    return discord.Embed(title=title, description=description, color=color or ACCENT)


def _footer(embed: discord.Embed, ctx: commands.Context, text: str | None = None) -> discord.Embed:
    embed.set_footer(
        text=text or f"Requested by {ctx.author.display_name}",
        icon_url=ctx.author.display_avatar.url,
    )
    return embed


def _wasted_image(raw: bytes) -> io.BytesIO:
    """GTA-style 'WASTED' overlay: desaturated, darkened avatar with a red banner."""
    avatar = Image.open(io.BytesIO(raw)).convert("RGBA").resize((512, 512))
    gray = ImageOps.grayscale(avatar).convert("RGB")
    gray = ImageEnhance.Brightness(gray).enhance(0.55)
    canvas = gray.convert("RGBA")

    band = Image.new("RGBA", (512, 150), (0, 0, 0, 175))
    canvas.alpha_composite(band, (0, 181))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype(str(FONT_PATH), 104)
    except Exception:
        font = ImageFont.load_default()
    text = "WASTED"
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    x = (512 - (right - left)) // 2 - left
    y = 181 + (150 - (bottom - top)) // 2 - top
    draw.text((x + 4, y + 4), text, font=font, fill=(0, 0, 0, 200))
    draw.text((x, y), text, font=font, fill=(206, 32, 41, 255))

    out = io.BytesIO()
    canvas.convert("RGB").save(out, "PNG")
    out.seek(0)
    return out


# ───────────────────────────── interactive views ─────────────────────────────
class RPSView(discord.ui.View):
    def __init__(self, ctx: commands.Context):
        super().__init__(timeout=30)
        self.ctx = ctx
        self.message: discord.Message | None = None
        for name, emoji in RPS_EMOJI.items():
            button = discord.ui.Button(
                label=name.title(), emoji=emoji, style=discord.ButtonStyle.secondary
            )
            button.callback = self._make_callback(name)
            self.add_item(button)

    def _make_callback(self, choice: str):
        async def callback(interaction: discord.Interaction):
            self.stop()
            for child in self.children:
                child.disabled = True
            await interaction.response.edit_message(
                embed=rps_result_embed(self.ctx, choice), view=self
            )

        return callback

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.ctx.author.id:
            return True
        await interaction.response.send_message("This game isn't yours. Run `rps` yourself.", ephemeral=True)
        return False

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        if self.message:
            try:
                await self.message.edit(
                    embed=_embed(f"{E['FUN_RPS']} Rock Paper Scissors", "Time's up, you didn't pick anything."),
                    view=self,
                )
            except discord.HTTPException:
                pass


def rps_result_embed(ctx: commands.Context, player: str) -> discord.Embed:
    bot_choice = random.choice(list(RPS_EMOJI))
    if player == bot_choice:
        verdict, color = "It's a tie!", discord.Color.gold()
    elif RPS_BEATS[player] == bot_choice:
        verdict, color = "You win!", discord.Color.green()
    else:
        verdict, color = "I win!", discord.Color.red()
    embed = _embed(
        f"{E['FUN_RPS']} Rock Paper Scissors",
        f"**You:** {RPS_EMOJI[player]} {player.title()}\n"
        f"**Me:** {RPS_EMOJI[bot_choice]} {bot_choice.title()}\n\n"
        f"**{verdict}**",
        color=color,
    )
    return _footer(embed, ctx)


class TriviaView(discord.ui.View):
    def __init__(self, ctx, question: str, answers: list[str], correct: int, category: str):
        super().__init__(timeout=25)
        self.ctx = ctx
        self.question = question
        self.answers = answers
        self.correct = correct
        self.category = category
        self.tried: set[int] = set()
        self.message: discord.Message | None = None
        for index, answer in enumerate(answers):
            button = discord.ui.Button(
                label=f"{'ABCD'[index]}. {answer}"[:80], style=discord.ButtonStyle.secondary
            )
            button.callback = self._make_callback(index)
            self.add_item(button)

    def _question_embed(self) -> discord.Embed:
        embed = _embed(
            f"{E['FUN_TRIVIA']} Trivia",
            f"**{self.question}**\n\n"
            + "\n".join(f"**{'ABCD'[i]}.** {a}" for i, a in enumerate(self.answers))
            + "\n\n-# First correct answer wins. You have 25 seconds.",
        )
        embed.set_footer(text=f"Category: {self.category}")
        return embed

    def _finish(self, winner: discord.abc.User | None) -> discord.Embed:
        for index, child in enumerate(self.children):
            child.disabled = True
            child.style = (
                discord.ButtonStyle.success if index == self.correct else discord.ButtonStyle.secondary
            )
        answer = f"**{'ABCD'[self.correct]}. {self.answers[self.correct]}**"
        if winner is None:
            return _embed(
                f"{E['FUN_TRIVIA']} Trivia: time's up",
                f"{self.question}\n\nThe correct answer was {answer}.",
                color=discord.Color.red(),
            )
        return _embed(
            f"{E['FUN_TROPHY']} Trivia: {winner.display_name} got it!",
            f"{self.question}\n\nThe correct answer was {answer}.",
            color=discord.Color.green(),
        )

    def _make_callback(self, index: int):
        async def callback(interaction: discord.Interaction):
            if interaction.user.id in self.tried:
                return await interaction.response.send_message("You already answered.", ephemeral=True)
            self.tried.add(interaction.user.id)
            if index != self.correct:
                return await interaction.response.send_message(
                    "Wrong answer! Let someone else try.", ephemeral=True
                )
            self.stop()
            await interaction.response.edit_message(embed=self._finish(interaction.user), view=self)

        return callback

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(embed=self._finish(None), view=self)
            except discord.HTTPException:
                pass


# ───────────────────────────── the cog ─────────────────────────────
class Fun(commands.Cog):
    """Fun commands and mini-games."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._session: aiohttp.ClientSession | None = None
        self.number_games: dict[int, dict] = {}
        self.typing_channels: set[int] = set()
        # reaction-GIF engine
        self._gif_pool: dict[str, list[tuple[str, str | None]]] = {}
        self._gif_seen: dict[str, deque] = {}
        self._gif_refilling: set[str] = set()
        self._nekos_gifs: set[str] | None = None
        self._tasks: set[asyncio.Task] = set()

    async def cog_load(self):
        # Warm up in the background: learn which nekos.best categories are GIFs
        # and warn in the console about actions that have no working GIF source.
        self._spawn(self._startup_check())

    def _spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _startup_check(self):
        gifs = await self._nekos_gif_set()
        if gifs is None:
            print("[fun] nekos.best unreachable - using waifu.pics only")
            return
        missing = [
            name for name, act in ACTIONS.items()
            if not act.waifu and (not act.nekos or act.nekos not in gifs)
        ]
        if missing:
            print(f"[fun] no GIF source for: {', '.join(missing)} (text-only)")

    async def cog_unload(self):
        for task in list(self._tasks):
            task.cancel()
        if self._session and not self._session.closed:
            await self._session.close()

    # ── http helpers ──
    @property
    def session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(headers={"User-Agent": "SupraBot/1.0"})
        return self._session

    async def _get_json(self, url: str):
        try:
            async with self.session.get(url, timeout=aiohttp.ClientTimeout(total=8)) as response:
                if response.status != 200:
                    return None
                return await response.json(content_type=None)
        except Exception:
            return None

    async def _post_json(self, url: str, payload: dict):
        try:
            async with self.session.post(
                url, json=payload, timeout=aiohttp.ClientTimeout(total=8)
            ) as response:
                if response.status != 200:
                    return None
                return await response.json(content_type=None)
        except Exception:
            return None

    async def _nekos_gif_set(self) -> set[str] | None:
        """nekos.best categories that serve GIFs (cached). None = unreachable."""
        if self._nekos_gifs is None:
            data = await self._get_json(f"{NEKOS_API}/endpoints")
            if isinstance(data, dict):
                self._nekos_gifs = {
                    name for name, info in data.items()
                    if isinstance(info, dict) and info.get("format") == "gif"
                }
        return self._nekos_gifs

    async def _fetch_nekos(self, category: str) -> list[tuple[str, str | None]]:
        gifs = await self._nekos_gif_set()
        if gifs is not None and category not in gifs:
            return []
        data = await self._get_json(f"{NEKOS_API}/{category}?amount={GIF_POOL_SIZE}")
        out: list[tuple[str, str | None]] = []
        try:
            for item in data["results"]:
                if item.get("url"):
                    out.append((item["url"], item.get("anime_name")))
        except (TypeError, KeyError, AttributeError):
            pass
        return out

    async def _fetch_waifu(self, category: str) -> list[tuple[str, str | None]]:
        data = await self._post_json(f"{WAIFU_API}/many/sfw/{category}", {"exclude": []})
        urls: list[str] = []
        if isinstance(data, dict) and isinstance(data.get("files"), list):
            urls = [u for u in data["files"] if isinstance(u, str)]
        if not urls:
            single = await self._get_json(f"{WAIFU_API}/sfw/{category}")
            if isinstance(single, dict) and single.get("url"):
                urls = [single["url"]]
        random.shuffle(urls)
        return [(u, None) for u in urls[:GIF_POOL_SIZE]]

    async def _refill_gifs(self, action: str) -> None:
        if action in self._gif_refilling:
            return
        self._gif_refilling.add(action)
        try:
            act = ACTIONS[action]
            jobs = []
            if act.nekos:
                jobs.append(self._fetch_nekos(act.nekos))
            if act.waifu:
                jobs.append(self._fetch_waifu(act.waifu))
            results = await asyncio.gather(*jobs, return_exceptions=True)
            pool = self._gif_pool.setdefault(action, [])
            known = {url for url, _ in pool}
            fresh: list[tuple[str, str | None]] = []
            for result in results:
                if isinstance(result, list):
                    fresh.extend(item for item in result if item[0] not in known)
            random.shuffle(fresh)           # mix both sources for variety
            pool.extend(fresh)
        finally:
            self._gif_refilling.discard(action)

    async def _action_gif(self, action: str) -> tuple[str | None, str | None]:
        """(gif_url, anime_name). Served from a prefetched pool for instant replies."""
        pool = self._gif_pool.setdefault(action, [])
        if len(pool) < GIF_POOL_LOW:
            if pool:
                self._spawn(self._refill_gifs(action))   # top up in the background
            else:
                await self._refill_gifs(action)          # nothing cached: wait once
        seen = self._gif_seen.setdefault(action, deque(maxlen=20))
        if pool:
            item = pool.pop(random.randrange(len(pool)))
            seen.append(item)
            return item
        if seen:                                          # APIs down: reuse an old GIF
            return random.choice(list(seen))
        return None, None

    async def _action(self, ctx: commands.Context, action: str, member: discord.Member | None):
        act = ACTIONS[action]
        a = f"**{ctx.author.display_name}**"
        if member is None or member.id == ctx.author.id:
            sentence = act.self_text.format(a=a)
        else:
            sentence = act.text.format(a=a, b=f"**{member.display_name}**")
        embed = _embed(f"{act.icon} {action.title()}", sentence)
        gif, anime = await self._action_gif(action)
        if gif:
            embed.set_image(url=gif)
        footer = f"Requested by {ctx.author.display_name}"
        if anime:
            footer += f" • {anime}"
        await ctx.send(embed=_footer(embed, ctx, footer), allowed_mentions=NO_PING)

    # ═════ reaction-GIF commands (generated from utils/actions.py) ═════
    for _name, _spec in ACTIONS.items():
        vars()[f"cmd_{_name}"] = _make_action_command(_name, _spec.required)
    del _name, _spec

    # ═════════════════════════ FUN ═════════════════════════
    @commands.command(name="wasted")
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def wasted(self, ctx: commands.Context, member: discord.Member = None):
        member = member or ctx.author
        async with ctx.typing():
            raw = await member.display_avatar.replace(size=512, format="png").read()
            loop = asyncio.get_running_loop()
            image = await loop.run_in_executor(None, _wasted_image, raw)
        embed = _embed(f"{E['FUN_WASTED']} Wasted", f"**{member.display_name}** is wasted.", color=discord.Color.dark_red())
        embed.set_image(url="attachment://wasted.png")
        await ctx.send(embed=_footer(embed, ctx), file=discord.File(image, "wasted.png"), allowed_mentions=NO_PING)

    @commands.command(name="8ball", aliases=["eightball", "8b"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def eight_ball(self, ctx, *, question: str):
        embed = _embed(
            f"{E['FUN_8BALL']} Magic 8-Ball",
            f"**Question:** {question[:300]}\n**Answer:** {random.choice(EIGHT_BALL)}",
        )
        await ctx.send(embed=_footer(embed, ctx), allowed_mentions=NO_PING)

    @commands.command(name="meme")
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def meme(self, ctx):
        data = None
        for _ in range(3):
            candidate = await self._get_json("https://meme-api.com/gimme")
            if isinstance(candidate, dict) and candidate.get("url") and not candidate.get("nsfw"):
                data = candidate
                break
        if data is None:
            return await ctx.send(embed=_embed(f"{E['ERROR']} Meme", "The meme service is busy. Try again in a moment.", color=discord.Color.red()))
        embed = _embed(f"{E['FUN_MEME']} {str(data.get('title', 'Meme'))[:240]}")
        if data.get("postLink"):
            embed.url = data["postLink"]
        embed.set_image(url=data["url"])
        embed.set_footer(text=f"r/{data.get('subreddit', 'memes')} • 👍 {data.get('ups', 0)} • Requested by {ctx.author.display_name}")
        await ctx.send(embed=embed)

    @commands.command(name="joke")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def joke(self, ctx):
        data = await self._get_json("https://official-joke-api.appspot.com/random_joke")
        if isinstance(data, dict) and data.get("setup") and data.get("punchline"):
            setup, punchline = data["setup"], data["punchline"]
        else:
            setup, punchline = random.choice(FALLBACK_JOKES)
        embed = _embed(f"{E['FUN_JOKE']} Joke", f"{setup}\n\n||{punchline}||")
        await ctx.send(embed=_footer(embed, ctx))

    @commands.command(name="call")
    @commands.guild_only()
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def call(self, ctx, member: discord.Member):
        name = member.display_name
        message = await ctx.send(embed=_embed(f"{E['FUN_CALL']} Calling...", f"📞 Calling **{name}**..."), allowed_mentions=NO_PING)
        await asyncio.sleep(2)
        await message.edit(embed=_embed(f"{E['FUN_CALL']} Ringing...", f"🔔 **{name}**'s phone is ringing..."))
        await asyncio.sleep(2.5)
        status, text = random.choice(CALL_RESULTS)
        color = discord.Color.green() if status == "picked up the call" else discord.Color.red()
        await message.edit(embed=_footer(_embed(f"{E['FUN_CALL']} Call ended", text.format(m=name), color=color), ctx))

    @commands.command(name="post")
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def post(self, ctx, *, text: str):
        embed = discord.Embed(description=text[:1000], color=ACCENT, timestamp=discord.utils.utcnow())
        embed.set_author(name=f"{ctx.author.display_name} (@{ctx.author.name})", icon_url=ctx.author.display_avatar.url)
        if ctx.message.attachments and (ctx.message.attachments[0].content_type or "").startswith("image/"):
            embed.set_image(url=ctx.message.attachments[0].url)
        embed.add_field(name="❤️ Likes", value=f"{random.randint(5, 9999):,}")
        embed.add_field(name="🔁 Reposts", value=f"{random.randint(0, 999):,}")
        embed.add_field(name="💬 Replies", value=f"{random.randint(0, 499):,}")
        embed.set_footer(text=f"{E['FUN_POST']} Posted via {self.bot.BOT_NAME}")
        await ctx.send(embed=embed, allowed_mentions=NO_PING)

    # ═════════════════════════ GAMES ═════════════════════════
    @commands.command(name="coinflip", aliases=["cf", "flip", "coin"])
    @commands.cooldown(1, 2, commands.BucketType.user)
    async def coinflip(self, ctx, guess: str = None):
        result = random.choice(["heads", "tails"])
        text = f"The coin landed on **{result.title()}**!"
        color = ACCENT
        if guess:
            guess = guess.lower()
            if guess in ("h", "head"):
                guess = "heads"
            elif guess in ("t", "tail"):
                guess = "tails"
            if guess in ("heads", "tails"):
                won = guess == result
                text += f"\nYou guessed **{guess.title()}**: " + ("you win! 🎉" if won else "you lose.")
                color = discord.Color.green() if won else discord.Color.red()
        await ctx.send(embed=_footer(_embed(f"{E['FUN_COIN']} Coin Flip", text, color=color), ctx))

    @commands.command(name="dice", aliases=["roll"])
    @commands.cooldown(1, 2, commands.BucketType.user)
    async def dice(self, ctx, spec: str = "1d6"):
        match = re.fullmatch(r"(?:(\d{1,2})d)?(\d{1,4})", spec.lower())
        if not match:
            return await ctx.send(embed=_embed(f"{E['ERROR']} Dice", f"Use `{ctx.prefix}dice 6`, `{ctx.prefix}dice 2d6` or `{ctx.prefix}dice 20`.", color=discord.Color.red()))
        count, sides = int(match.group(1) or 1), int(match.group(2))
        if not 1 <= count <= 10 or not 2 <= sides <= 1000:
            return await ctx.send(embed=_embed(f"{E['ERROR']} Dice", "Roll 1-10 dice with 2-1000 sides each.", color=discord.Color.red()))
        rolls = [random.randint(1, sides) for _ in range(count)]
        detail = " + ".join(f"`{r}`" for r in rolls) if count > 1 else ""
        text = f"Rolled **{count}d{sides}**: " + (f"{detail} = **{sum(rolls)}**" if count > 1 else f"**{rolls[0]}**")
        await ctx.send(embed=_footer(_embed(f"{E['FUN_DICE']} Dice Roll", text), ctx))

    @commands.command(name="rps")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def rps(self, ctx, choice: str = None):
        if choice:
            choice = choice.lower()
            alias = {"r": "rock", "p": "paper", "s": "scissors", "scissor": "scissors"}
            choice = alias.get(choice, choice)
            if choice not in RPS_EMOJI:
                return await ctx.send(embed=_embed(f"{E['ERROR']} Rock Paper Scissors", "Pick `rock`, `paper` or `scissors`.", color=discord.Color.red()))
            return await ctx.send(embed=rps_result_embed(ctx, choice))
        view = RPSView(ctx)
        view.message = await ctx.send(
            embed=_embed(f"{E['FUN_RPS']} Rock Paper Scissors", "Pick your move below!"), view=view
        )

    @commands.group(name="numberguess", aliases=["ng", "guess"], invoke_without_command=True)
    @commands.guild_only()
    async def numberguess(self, ctx):
        game = self.number_games.get(ctx.channel.id)
        if game and time.monotonic() - game["started"] < NUMBERGUESS_LIMIT:
            return await ctx.send(embed=_embed(f"{E['FUN_GUESS']} Number Guess", f"A game is already running here! Type a number from 1 to 100, or use `{ctx.prefix}numberguess stop`.", color=discord.Color.red()))
        self.number_games[ctx.channel.id] = {
            "number": random.randint(1, 100),
            "started": time.monotonic(),
            "host": ctx.author.id,
            "guesses": 0,
        }
        await ctx.send(embed=_embed(
            f"{E['FUN_GUESS']} Number Guess",
            "I'm thinking of a number between **1 and 100**.\n"
            "Type your guesses in this channel, anyone can play!\n"
            f"-# Ends after 5 minutes, or use `{ctx.prefix}numberguess stop`.",
        ))

    @numberguess.command(name="stop", aliases=["end", "cancel"])
    @commands.guild_only()
    async def numberguess_stop(self, ctx):
        game = self.number_games.get(ctx.channel.id)
        if not game:
            return await ctx.send(embed=_embed(f"{E['FUN_GUESS']} Number Guess", "No game is running in this channel."))
        if ctx.author.id != game["host"] and not ctx.author.guild_permissions.manage_messages:
            return await ctx.send(embed=_embed(f"{E['ERROR']} Number Guess", "Only the host or a moderator can stop the game.", color=discord.Color.red()))
        self.number_games.pop(ctx.channel.id, None)
        await ctx.send(embed=_embed(f"{E['FUN_GUESS']} Number Guess stopped", f"The number was **{game['number']}**."))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or message.guild is None:
            return
        game = self.number_games.get(message.channel.id)
        if not game:
            return
        content = message.content.strip()
        if not content.isdigit() or len(content) > 4:
            return
        if time.monotonic() - game["started"] > NUMBERGUESS_LIMIT:
            self.number_games.pop(message.channel.id, None)
            return
        guess = int(content)
        game["guesses"] += 1
        if guess == game["number"]:
            self.number_games.pop(message.channel.id, None)
            embed = _embed(
                f"{E['FUN_TROPHY']} {message.author.display_name} guessed it!",
                f"The number was **{guess}**. Total guesses: **{game['guesses']}**.",
                color=discord.Color.green(),
            )
            try:
                await message.reply(embed=embed, mention_author=False)
            except discord.HTTPException:
                await message.channel.send(embed=embed)
        else:
            hint = "⬆️ Higher!" if guess < game["number"] else "⬇️ Lower!"
            try:
                await message.reply(hint, mention_author=False)
            except discord.HTTPException:
                pass

    @commands.command(name="trivia")
    @commands.guild_only()
    @commands.cooldown(1, 8, commands.BucketType.channel)
    async def trivia(self, ctx):
        data = await self._get_json("https://opentdb.com/api.php?amount=1&type=multiple")
        question = correct = None
        wrong: list[str] = []
        category = "General"
        try:
            item = data["results"][0]
            question = html.unescape(item["question"])
            correct = html.unescape(item["correct_answer"])
            wrong = [html.unescape(a) for a in item["incorrect_answers"]]
            category = html.unescape(item.get("category", "General"))
        except (TypeError, KeyError, IndexError):
            question = None
        if not question or len(wrong) != 3:
            question, correct, wrong = random.choice(TRIVIA_FALLBACK)
            wrong = list(wrong)
        answers = wrong + [correct]
        random.shuffle(answers)
        view = TriviaView(ctx, question, answers, answers.index(correct), category)
        view.message = await ctx.send(embed=view._question_embed(), view=view)

    @commands.command(name="slots", aliases=["slot"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def slots(self, ctx):
        reels = [random.choice(SLOT_SYMBOLS) for _ in range(3)]
        spin = "🔄"
        title = f"{E['FUN_SLOTS']} Slots"
        message = await ctx.send(embed=_embed(title, f"**[ {spin} | {spin} | {spin} ]**"))
        for shown in range(1, 4):
            await asyncio.sleep(0.8)
            parts = [reels[i] if i < shown else spin for i in range(3)]
            await message.edit(embed=_embed(title, f"**[ {' | '.join(parts)} ]**"))
        if len(set(reels)) == 1:
            verdict, color = "🎉 **JACKPOT!** Three of a kind!", discord.Color.gold()
        elif len(set(reels)) == 2:
            verdict, color = "✨ Two of a kind, nice!", discord.Color.green()
        else:
            verdict, color = "😢 No match. Better luck next time.", discord.Color.red()
        await message.edit(embed=_footer(_embed(title, f"**[ {' | '.join(reels)} ]**\n\n{verdict}", color=color), ctx))

    @commands.command(name="fasttype", aliases=["ft", "typerace"])
    @commands.guild_only()
    async def fasttype(self, ctx):
        if ctx.channel.id in self.typing_channels:
            return await ctx.send(embed=_embed(f"{E['FUN_TYPE']} Fast Type", "A race is already running in this channel.", color=discord.Color.red()))
        self.typing_channels.add(ctx.channel.id)
        try:
            sentence = random.choice(TYPE_SENTENCES)
            # Zero-width spaces break copy-paste: pasted text will not match.
            shown = ZERO_WIDTH.join(sentence)
            await ctx.send(embed=_embed(
                f"{E['FUN_TYPE']} Fast Type",
                f"First to type this sentence exactly wins!\n\n**`{shown}`**\n\n-# You have 30 seconds. Copy-paste won't work.",
            ))
            started = time.monotonic()
            target = sentence.lower()

            def check(m: discord.Message) -> bool:
                return (
                    m.channel.id == ctx.channel.id
                    and not m.author.bot
                    and m.content.strip().lower() == target
                )

            try:
                winner_message = await self.bot.wait_for("message", check=check, timeout=30)
            except asyncio.TimeoutError:
                return await ctx.send(embed=_embed(f"{E['FUN_TYPE']} Fast Type", "Time's up, nobody typed it in time.", color=discord.Color.red()))
            elapsed = max(time.monotonic() - started, 0.1)
            wpm = (len(sentence) / 5) / (elapsed / 60)
            await winner_message.reply(
                embed=_embed(
                    f"{E['FUN_TROPHY']} {winner_message.author.display_name} wins!",
                    f"Time: **{elapsed:.2f}s**  •  Speed: **{wpm:.0f} WPM**",
                    color=discord.Color.green(),
                ),
                mention_author=False,
            )
        finally:
            self.typing_channels.discard(ctx.channel.id)


async def setup(bot: commands.Bot):
    await bot.add_cog(Fun(bot))
