from typing import Optional

import discord
from discord import app_commands, ui
from discord.ext import commands
import aiosqlite
from pathlib import Path


from XEON.emojis import E as _EMGR, FALLBACK_EMOJI
import re as _re

_LOCAL_KEY_MAP = {
    "success": "SUCCESS",
    "error": "ERROR",
    "info": "INFO",
    "dot": "DOT",
    "reply": "REPLY",
}

def E(key: str) -> discord.PartialEmoji:
    s = _EMGR[_LOCAL_KEY_MAP.get(key, key.upper())]
    m = _re.match(r'<(a)?:([A-Za-z0-9_]+):(\d+)>', s)
    if m:
        return discord.PartialEmoji(name=m.group(2), id=int(m.group(3)), animated=bool(m.group(1)))
    return FALLBACK_EMOJI

def ES(key: str) -> str:
    return _EMGR[_LOCAL_KEY_MAP.get(key, key.upper())]

DB_DIR = Path("db")
DB_PATH = DB_DIR / "autoresponder.db"
DEFAULT_ACCENT = discord.Colour(0x000000)


async def init_db():
    DB_DIR.mkdir(exist_ok=True)
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS autoresponses (
                guild_id  INTEGER NOT NULL,
                trigger   TEXT NOT NULL,
                response  TEXT NOT NULL,
                match_type TEXT DEFAULT 'exact',
                PRIMARY KEY (guild_id, trigger)
            )
        """)
        await db.commit()


def _err(t):
    v = ui.LayoutView(); c = ui.Container(accent_color=DEFAULT_ACCENT)
    c.add_item(ui.TextDisplay(f"{ES('error')} {t}")); v.add_item(c); return v

def _ok(t):
    v = ui.LayoutView(); c = ui.Container(accent_color=DEFAULT_ACCENT)
    c.add_item(ui.TextDisplay(f"{ES('success')} {t}")); v.add_item(c); return v


MATCH_LABELS = {
    "exact": ("Exact Match (Single)", "exactly"),
    "contains": ("Contains", "when the message contains it"),
    "startswith": ("Starts With", "when the message starts with it"),
}


def _clean_response(text: str) -> str:
    """Slash options are single-line, so accept a literal \\n as a line break."""
    return text.replace("\\n", "\n").strip()


def _configured_view(trigger: str, response: str, match_type: str):
    label, how = MATCH_LABELS.get(match_type, MATCH_LABELS["exact"])
    shown = response if len(response) <= 900 else response[:900] + "..."
    quoted = "\n".join(f"> {line}" if line.strip() else ">" for line in shown.splitlines())
    v = ui.LayoutView(); c = ui.Container(accent_color=DEFAULT_ACCENT)
    c.add_item(ui.TextDisplay(f"{ES('success')} **Auto-Response Configured**"))
    c.add_item(ui.Separator())
    c.add_item(ui.TextDisplay(f"-# Successfully set up automation matching trigger {how}."))
    c.add_item(ui.TextDisplay(
        f"**Trigger** {ES('arrow')} `{trigger[:100]}`\n"
        f"**Message** {ES('arrow')}\n{quoted}\n"
        f"**Match Type** {ES('arrow')} `{label}`"
    ))
    v.add_item(c); return v


async def _save_response(guild_id: int, trigger: str, response: str, match_type: str):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "INSERT OR REPLACE INTO autoresponses VALUES (?,?,?,?)",
            (guild_id, trigger, response, match_type),
        )
        await db.commit()


class AutoRespondModal(ui.Modal, title="Add Auto-Response"):
    """Multi-line message box (slash options cannot contain line breaks)."""

    message = ui.TextInput(
        label="Response message",
        style=discord.TextStyle.paragraph,
        placeholder="Write the reply here. Press Enter for new lines.",
        max_length=1900,
    )

    def __init__(self, trigger: str, match_type: str):
        super().__init__()
        self.trigger = trigger
        self.match_type = match_type

    async def on_submit(self, interaction: discord.Interaction):
        response = _clean_response(str(self.message.value))
        await _save_response(interaction.guild.id, self.trigger, response, self.match_type)
        await interaction.response.send_message(view=_configured_view(self.trigger, response, self.match_type))


def _list_view(triggers, prefix):
    v = ui.LayoutView(); c = ui.Container(accent_color=DEFAULT_ACCENT)
    c.add_item(ui.TextDisplay(f"{ES('reply')} **Autoresponses [{len(triggers)}]**"))
    c.add_item(ui.Separator())
    if not triggers:
        c.add_item(ui.TextDisplay(f"-# No autoresponses set. Use `{prefix}ar add <trigger> | <response>`"))
    else:
        lines = []
        for i, (t, r, mt) in enumerate(triggers, 1):
            lines.append(f"`{i:02d}.` `{t}` → `{r[:60]}{'...' if len(r) > 60 else ''}` *(`{mt}`)*")
        c.add_item(ui.TextDisplay("\n".join(lines)))
    v.add_item(c); return v


# ───────── slash commands: /auto respond add | remove | list ─────────
auto_group = app_commands.Group(
    name="auto",
    description="Automation commands",
    guild_only=True,
    default_permissions=discord.Permissions(manage_messages=True),
)
respond_group = app_commands.Group(
    name="respond", description="Auto-response commands", parent=auto_group
)


def _can_manage(interaction: discord.Interaction) -> bool:
    perms = interaction.permissions
    return bool(perms.manage_messages or perms.administrator)


async def _deny(interaction: discord.Interaction):
    await interaction.response.send_message(
        view=_err("You need the **Manage Messages** permission to use this."), ephemeral=True
    )


@respond_group.command(name="add", description="Reply automatically when a message matches a trigger")
@app_commands.describe(
    trigger="The text that sets it off",
    message="Reply text (leave empty to type a multi-line message in a box)",
    match="How the trigger is matched (default: exact)",
)
@app_commands.choices(match=[
    app_commands.Choice(name="Exact match", value="exact"),
    app_commands.Choice(name="Contains", value="contains"),
    app_commands.Choice(name="Starts with", value="startswith"),
])
async def slash_respond_add(
    interaction: discord.Interaction,
    trigger: str,
    message: Optional[str] = None,
    match: Optional[app_commands.Choice[str]] = None,
):
    if not _can_manage(interaction):
        return await _deny(interaction)
    match_type = match.value if match else "exact"
    trigger = trigger.strip()
    if not trigger:
        return await interaction.response.send_message(view=_err("The trigger can't be empty."), ephemeral=True)
    if message is None:
        return await interaction.response.send_modal(AutoRespondModal(trigger, match_type))
    response = _clean_response(message)
    if not response:
        return await interaction.response.send_message(view=_err("The message can't be empty."), ephemeral=True)
    await _save_response(interaction.guild.id, trigger, response, match_type)
    await interaction.response.send_message(view=_configured_view(trigger, response, match_type))


@respond_group.command(name="remove", description="Remove an auto-response")
@app_commands.describe(trigger="The trigger to remove")
async def slash_respond_remove(interaction: discord.Interaction, trigger: str):
    if not _can_manage(interaction):
        return await _deny(interaction)
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "DELETE FROM autoresponses WHERE guild_id=? AND trigger=?",
            (interaction.guild.id, trigger.strip()),
        )
        await db.commit()
    await interaction.response.send_message(view=_ok(f"Removed autoresponse `{trigger.strip()}`"))


@respond_group.command(name="list", description="Show all auto-responses")
async def slash_respond_list(interaction: discord.Interaction):
    if not _can_manage(interaction):
        return await _deny(interaction)
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT trigger, response, match_type FROM autoresponses WHERE guild_id=?",
            (interaction.guild.id,),
        ) as cur:
            rows = await cur.fetchall()
    await interaction.response.send_message(view=_list_view(rows, "/"))


class Autoresponder(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        await init_db()
        self.bot.tree.add_command(auto_group, override=True)

    async def cog_unload(self):
        self.bot.tree.remove_command("auto")

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return

        content = message.content.strip().lower()
        if not content:
            return

        async with aiosqlite.connect(str(DB_PATH)) as db:
            async with db.execute(
                "SELECT trigger, response, match_type FROM autoresponses WHERE guild_id=?",
                (message.guild.id,),
            ) as cur:
                rows = await cur.fetchall()

        for trigger, response, match_type in rows:
            t = trigger.lower()
            matched = False
            if match_type == "exact" and content == t:
                matched = True
            elif match_type == "contains" and t in content:
                matched = True
            elif match_type == "startswith" and content.startswith(t):
                matched = True

            if matched:
                response = (response
                    .replace("{user}", message.author.mention)
                    .replace("{user_name}", message.author.name)
                    .replace("{server}", message.guild.name)
                    .replace("{channel}", message.channel.mention))
                try:
                    await message.reply(response, mention_author=False)
                except Exception:
                    try:
                        await message.channel.send(response)
                    except Exception:
                        pass
                break

    @commands.group(name="autoresponder", aliases=["ar", "autoresponse"], invoke_without_command=True)
    @commands.has_permissions(manage_messages=True)
    async def autoresponder(self, ctx):
        try:
            from utils.category_help import send_category_help
            if await send_category_help(ctx, "autoresponder", self.bot):
                return
        except Exception:
            pass
        v = ui.LayoutView(); c = ui.Container(accent_color=DEFAULT_ACCENT)
        c.add_item(ui.TextDisplay(f"{ES('info')} **Autoresponder Commands**"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(
            f"`{ctx.prefix}ar add <trigger> | <response>` — Add (exact match)\n"
            f"`{ctx.prefix}ar addcontains <trigger> | <response>` — Triggers if msg contains text\n"
            f"`{ctx.prefix}ar addstart <trigger> | <response>` — Triggers on startswith\n"
            f"`{ctx.prefix}ar remove <trigger>` — Remove an autoresponse\n"
            f"`{ctx.prefix}ar list` — List all autoresponses\n"
            f"`{ctx.prefix}ar clear` — Remove all autoresponses\n\n"
            f"-# Variables: `{{user}}`, `{{user_name}}`, `{{server}}`, `{{channel}}`"
        ))
        v.add_item(c); await ctx.send(view=v)

    async def _add(self, ctx, args, match_type):
        if "|" not in args:
            await ctx.send(view=_err("Format: `trigger | response`"))
            return
        trigger, _, response = args.partition("|")
        trigger, response = trigger.strip(), _clean_response(response)
        if not trigger or not response:
            await ctx.send(view=_err("Both trigger and response are required."))
            return

        await _save_response(ctx.guild.id, trigger, response, match_type)
        await ctx.send(view=_configured_view(trigger, response, match_type))

    @autoresponder.command(name="add")
    @commands.has_permissions(manage_messages=True)
    async def add(self, ctx, *, args: str):
        await self._add(ctx, args, "exact")

    @autoresponder.command(name="addcontains")
    @commands.has_permissions(manage_messages=True)
    async def addcontains(self, ctx, *, args: str):
        await self._add(ctx, args, "contains")

    @autoresponder.command(name="addstart")
    @commands.has_permissions(manage_messages=True)
    async def addstart(self, ctx, *, args: str):
        await self._add(ctx, args, "startswith")

    @autoresponder.command(name="remove", aliases=["rm", "delete"])
    @commands.has_permissions(manage_messages=True)
    async def remove(self, ctx, *, trigger: str):
        async with aiosqlite.connect(str(DB_PATH)) as db:
            await db.execute(
                "DELETE FROM autoresponses WHERE guild_id=? AND trigger=?",
                (ctx.guild.id, trigger),
            )
            await db.commit()
        await ctx.send(view=_ok(f"Removed autoresponse `{trigger}`"))

    @autoresponder.command(name="list", aliases=["show"])
    @commands.has_permissions(manage_messages=True)
    async def list_(self, ctx):
        async with aiosqlite.connect(str(DB_PATH)) as db:
            async with db.execute(
                "SELECT trigger, response, match_type FROM autoresponses WHERE guild_id=?",
                (ctx.guild.id,),
            ) as cur:
                rows = await cur.fetchall()
        await ctx.send(view=_list_view(rows, ctx.prefix))

    @autoresponder.command(name="clear")
    @commands.has_permissions(administrator=True)
    async def clear(self, ctx):
        async with aiosqlite.connect(str(DB_PATH)) as db:
            await db.execute("DELETE FROM autoresponses WHERE guild_id=?", (ctx.guild.id,))
            await db.commit()
        await ctx.send(view=_ok("All autoresponses cleared."))


async def setup(bot):
    await bot.add_cog(Autoresponder(bot))
