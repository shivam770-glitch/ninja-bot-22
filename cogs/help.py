from utils.actions import ACTIONS, usage as _action_usage
import discord
from discord.ext import commands
from utils.config import BOT_NAME, DEFAULT_PREFIX, INVITE_URL, SUPPORT_SERVER as SUPPORT_URL
from discord import SelectOption
from discord.ui import (
    LayoutView, Container, Section, TextDisplay, Separator,
    Select, ActionRow, Thumbnail, Button
)
import traceback
import logging


ACCENT_COLOR   = discord.Color(0xFF5A1F)
BOT_TAGLINE    = " Supra - Security, Moderation & Music"


from XEON.emojis import E as _EMGR


CAT_EMOJI = _EMGR["GLOBAL"]

EMOJI_ANTINUKE = _EMGR["CAT_ANTINUKE"]
EMOJI_AUTOMOD = _EMGR["CAT_AUTOMOD"]
EMOJI_AUTOMATIONS = _EMGR["CAT_AUTOMATIONS"]
EMOJI_AUTOPOST = _EMGR["CAT_AUTOPOST"]
EMOJI_J2C = _EMGR["CAT_J2C"]
EMOJI_AUTOROLE = _EMGR["CAT_AUTOROLE"]
EMOJI_EMBED = _EMGR["CAT_EMBED"]
EMOJI_GENERAL = _EMGR["CAT_GENERAL"]
EMOJI_GIVEAWAY = _EMGR["CAT_GIVEAWAY"]
EMOJI_GREET = _EMGR["CAT_WELCOME"]
EMOJI_LOGGING = _EMGR["CAT_LOGGING"]
EMOJI_MODERATION = _EMGR["CAT_MODERATION"]
EMOJI_NOPREFIX = _EMGR["CAT_NOPREFIX"]
EMOJI_PREMIUM = _EMGR["CAT_PREMIUM"]
EMOJI_REACTIONROLES = _EMGR["CAT_REACTION"]
EMOJI_TICKET = _EMGR["CAT_TICKET"]
EMOJI_TRACKER = _EMGR["CAT_TRACKER"]


CATEGORY_COMMANDS = {
    "Antinuke": {
        "emoji": EMOJI_ANTINUKE,
        "description": "Advanced protection against server nuking and unauthorised actions. Enabling it also creates the Server Guardian role and keeps it at the top.",
        "sections": [
            {
                "header": "Antinuke",
                "commands": [
                    "antinuke", "antinuke enable",
                    "antinuke disable", "antinuke wizard",
                    "antinuke filters", "antinuke filter",
                    "antinuke logs", "antinuke punishment",
                ],
            },
            {
                "header": "Server Guardian",
                "commands": ["antinuke guardian"],
            },
            {
                "header": "ExtraOwner",
                "commands": [
                    "extraowner set", "extraowner reset",
                    "extraowner view", "extraowner clear",
                ],
            },
        ],
    },
    "AutoMod": {
        "emoji": EMOJI_AUTOMOD,
        "description": "Automatic moderation to keep your server safe from spam, invites, badwords and scam links. Badword filter turns on automatically with AutoMod; the shared whitelist bypass applies.",
        "sections": [
            {
                "header": "AutoMod",
                "commands": [
                    "automod", "automod enable",
                    "automod disable", "automod manage",
                    "automod settings", "automod rules",
                    "automod reset", "automod logging",
                ],
            },
            {
                "header": "Blacklist",
                "commands": [
                    "automod bl add", "automod bl remove",
                    "automod bl list",
                ],
            },
        ],
    },
    "Automations": {
        "emoji": EMOJI_AUTOMATIONS,
        "description": "Automatically react & respond — combines AutoReact and AutoResponder in one place.",
        "sections": [
            {
                "header": "AutoReact",
                "commands": [
                    "arc add", "arc channel",
                    "arc remove", "arc removechannel",
                    "arc list", "arc clear",
                ],
            },
            {
                "header": "AutoResponder",
                "commands": [
                    "ar add", "ar addcontains",
                    "ar addstart", "ar remove",
                    "ar list", "ar clear",
                ],
            },
        ],
    },
    "AutoPost": {
        "emoji": EMOJI_AUTOPOST,
        "description": "Automatically post PFP images (female, male, anime, random) in a channel every 45 seconds.",
        "dropdown_desc": "Auto-post PFP images in your channels",
        "sections": [
            {
                "header": "AutoPost",
                "commands": [
                    "autopost add", "autopost remove",
                    "autopost list", "autopost reset",
                ],
            },
        ],
    },
    "Join2Create": {
        "emoji": EMOJI_J2C,
        "description": "Join to Create temporary voice channels with a full button control panel (rename, limit, lock, trust, kick, ban, claim, transfer, delete).",
        "dropdown_desc": "Temporary voice channels with a control panel",
        "sections": [
            {
                "header": "Join to Create",
                "commands": [
                    "j2c", "j2c setup", "j2c panel",
                    "j2c config", "j2c reset",
                ],
            },
        ],
    },
    "AutoRole": {
        "emoji": EMOJI_AUTOROLE,
        "description": "Automatically assign roles to new members when they join.",
        "sections": [
            {
                "header": "Humans",
                "commands": [
                    "autorole humans add",
                    "autorole humans remove",
                    "autorole humans list",
                ],
            },
            {
                "header": "Bots",
                "commands": [
                    "autorole bots add",
                    "autorole bots remove",
                    "autorole bots list",
                ],
            },
            {
                "header": "Temporary Roles",
                "commands": ["temprole", "temprole remove", "temprole list"],
            },
        ],
    },
    "Embed": {
        "emoji": EMOJI_EMBED,
        "description": "Build and send rich embeds with a clean modal builder.",
        "sections": [
            {
                "header": "Embed",
                "commands": [
                    "embed", "embed create",
                ],
            },
        ],
    },
    "General": {
        "emoji": EMOJI_GENERAL,
        "description": "General information about the bot, its stats, and user profiles.",
        "sections": [
            {
                "header": "General",
                "commands": [
                    "ping", "pong", "stats",
                    "uptime", "system", "profile",
                ],
            },
        ],
    },
    "Giveaway": {
        "emoji": EMOJI_GIVEAWAY,
        "description": "Host and manage giveaways for your community.",
        "sections": [
            {
                "header": "Giveaway",
                "commands": [
                    "giveaway", "gstart", "gend",
                    "greroll", "glist", "gdelete",
                ],
            },
        ],
    },
    "Greet": {
        "emoji": EMOJI_GREET,
        "description": "Setup automatic welcome messages for new members.",
        "sections": [
            {
                "header": "Setup",
                "commands": [
                    "greet setup", "greet auto", "greet channel",
                    "greet type", "greet disable",
                ],
            },
            {
                "header": "Container Settings",
                "commands": [
                    "greet content", "greet title",
                    "greet description", "greet color",
                    "greet thumbnail", "greet image",
                ],
            },
            {
                "header": "Other",
                "commands": [
                    "greet message", "greet deleteafter",
                    "greet test", "greet config",
                    "greet variables",
                ],
            },
        ],
    },
    "Logging": {
        "emoji": EMOJI_LOGGING,
        "description": "Advanced per-event logging for your server.",
        "sections": [
            {
                "header": "Logging",
                "commands": [
                    "log setup", "log set",
                    "log enable", "log disable",
                    "log config", "log types",
                    "log reset",
                ],
            },
        ],
    },
    "Moderation": {
        "emoji": EMOJI_MODERATION,
        "description": "Powerful moderation, purge, channel and list utilities — all in one place.",
        "sections": [
            {
                "header": "Moderation",
                "commands": [
                    "ban", "fakeban", "softban",
                    "kick", "mute", "unmute",
                    "unban", "nick", "nuke",
                    "unbanall", "snipe",
                ],
            },
            {
                "header": "Lock & Hide",
                "commands": [
                    "lock", "unlock",
                    "lockall", "unlockall",
                    "hide", "unhide",
                    "hideall", "unhideall",
                    "slowmode", "unslowmode",
                ],
            },
            {
                "header": "Purge",
                "commands": [
                    "clear", "clearall",
                    "clearuser", "clearbots",
                    "clearembed", "clearmentions",
                    "clearreactions", "clearfiles",
                    "clearimages", "clearemoji",
                    "clearcontain",
                ],
            },
            {
                "header": "Channel",
                "commands": [
                    "channel create", "channel delete",
                    "channel rename", "channel clone",
                    "channel transfer",
                ],
            },
            {
                "header": "List",
                "commands": [
                    "list hypesquad", "list pending",
                    "list channels", "list timeouts",
                    "list hasperms", "list bans",
                    "list users", "list boosters",
                    "list emojis", "list bots",
                    "list admins", "list mods",
                    "list roles", "list invoice",
                    "list activedeveloper", "list joinedat",
                    "list early", "list inrole",
                    "list createdat", "list bughunters",
                ],
            },
        ],
    },
    "NoPrefix": {
        "emoji": EMOJI_NOPREFIX,
        "description": "Manage NoPrefix access — users that don't need a prefix.",
        "sections": [
            {
                "header": "NoPrefix",
                "commands": [
                    "np", "np add", "np remove",
                    "np list", "np check",
                ],
            },
        ],
    },
    "Premium": {
        "emoji": EMOJI_PREMIUM,
        "description": "Exclusive premium features for boosters and supporters.",
        "sections": [
            {
                "header": "Premium",
                "commands": [
                    "premium", "premstatus", "activate", "custombot",
                ],
            },
        ],
    },
    "ReactionRoles": {
        "emoji": EMOJI_REACTIONROLES,
        "description": "Bind emojis to roles for self-assignment & full role management in bulk.",
        "sections": [
            {
                "header": "Reaction Roles",
                "commands": [
                    "rr add", "rr remove",
                    "rr list", "rr clear",
                ],
            },
            {
                "header": "Role Management",
                "commands": [
                    "role add", "role all",
                    "role bots", "role colour",
                    "role create", "role delete",
                    "role humans", "role remove",
                    "role rename",
                ],
            },
            {
                "header": "Remove Role",
                "commands": [
                    "rrole", "rrole humans",
                    "rrole bots", "rrole all",
                ],
            },
        ],
    },
    "Ticket": {
        "emoji": EMOJI_TICKET,
        "description": "Powerful ticket system for support, applications, and reports.",
        "sections": [
            {
                "header": "Ticket",
                "commands": [
                    "ticket", "ticket setup",
                    "ticket logs", "ticket staff",
                    "ticket category", "ticket config",
                ],
            },
        ],
    },
    "Fun": {
        "emoji": _EMGR["CAT_FUN"],
        "dropdown_desc": "🎮 Actions • Memes • Games",
        "description": "Reaction GIFs, memes, jokes and mini-games to keep the chat alive.",
        "sections": [
            {
                "header": "Actions (GIF)",
                "commands": list(ACTIONS),
            },
            {
                "header": "Fun",
                "commands": [
                    "wasted", "8ball", "meme", "joke", "call", "post",
                ],
            },
            {
                "header": "Games",
                "commands": [
                    "coinflip", "dice", "rps", "numberguess",
                    "numberguess stop", "trivia", "slots", "fasttype",
                ],
            },
        ],
    },
    "Announcements": {
        "emoji": _EMGR["CAT_ANNOUNCE"],
        "dropdown_desc": "📢 Announce • Server roles",
        "description": "Styled announcements, boost thank-you messages and Supra's branded roles.",
        "sections": [
            {
                "header": "📢 Announcements",
                "commands": ["announce"],
            },
            {
                "header": "💎 Boost Messages",
                "commands": ["boost setup", "boost test", "boost status", "boost disable"],
            },
            {
                "header": "🛡️ Branded Roles",
                "commands": ["setuproles", "removeroles"],
            },
        ],
    },
    "Whitelist": {
        "emoji": _EMGR["CAT_WHITELIST"],
        "dropdown_desc": "✅ Shared Antinuke and AutoMod bypass settings",
        "description": "One member list with separate Antinuke feature and AutoMod bypass toggles.",
        "sections": [
            {
                "header": "Whitelist",
                "commands": [
                    "whitelist", "whitelist @member", "wl @member",
                    "whitelist add", "whitelist settings",
                    "whitelist remove", "whitelist list", "whitelist reset",
                ],
            },
        ],
    },
    "Reviews": {
        "emoji": _EMGR["CAT_REVIEW"],
        "dropdown_desc": "💬 Community reviews with scores",
        "description": "Let members leave scored reviews that are posted as clean cards.",
        "sections": [
            {
                "header": "Setup",
                "commands": ["review setup", "review panel", "review disable"],
            },
            {
                "header": "Manage",
                "commands": ["review stats", "review remove"],
            },
        ],
    },
    "Music": {
        "emoji": _EMGR["CAT_MUSIC"],
        "dropdown_desc": "🎧 Play • Queue • Filters • Lyrics • 24/7",
        "description": "Lavalink music player with queue, autoplay, filters, lyrics and 24/7 mode.",
        "sections": [
            {
                "header": "🎧 Playback",
                "commands": [
                    "play", "pause", "resume", "skip", "skipinto",
                    "nowplaying", "seek", "forward", "rewind", "replay",
                    "join", "leave", "forcefix",
                ],
            },
            {
                "header": "📜 Queue & Controls",
                "commands": [
                    "queue", "shuffle", "loop", "volume", "remove",
                    "move", "clearqueue", "history",
                ],
            },
            {
                "header": "👑 Modes & Extras",
                "commands": [
                    "autoplay", "247", "filter", "lyrics", "lavalink",
                ],
            },
        ],
    },
    "Tracker": {
        "emoji": EMOJI_TRACKER,
        "description": "Track messages, invites, and member activity.",
        "sections": [
            {
                "header": "Messages",
                "commands": [
                    "messages", "addmessages",
                    "removemessages", "resetmessages",
                ],
            },
            {
                "header": "Auto Setup",
                "commands": [
                    "goodbye auto", "goodbye test", "goodbye disable",
                    "invitelog auto", "invitelog disable",
                ],
            },
            {
                "header": "Tracking",
                "commands": [
                    "blacklistchannel", "unblacklistchannel",
                    "blacklistedchannels", "invites",
                    "tracker",
                ],
            },
        ],
    },
}


def _safe_emoji(emoji_str: str):
    if not emoji_str:
        return None
    if emoji_str.startswith("<") and emoji_str.endswith(">"):
        try:
            animated = emoji_str.startswith("<a:")
            parts = emoji_str.strip("<>").split(":")
            name = parts[-2]
            emoji_id = int(parts[-1])
            return discord.PartialEmoji(name=name, id=emoji_id, animated=animated)
        except Exception:
            return None
    return emoji_str


def _build_sections_text(sections: list) -> str:
    blocks = []
    for sec in sections:
        header = sec["header"]
        cmds = sec["commands"]
        cmds_inline = " ".join(f"`{c}`" for c in cmds)
        blocks.append(f"__**{header}**__ :\n{cmds_inline}")
    return "\n\n".join(blocks)


def _total_commands() -> int:
    total = 0
    for data in CATEGORY_COMMANDS.values():
        for sec in data["sections"]:
            total += len(sec["commands"])
    return total


def _make_container(*items) -> Container:
    return Container(*items, accent_color=ACCENT_COLOR)


HOME_VALUE = "__home__"
BROWSE_EMOJI = "☄️"      # ☄️  shown on the "Browse a category" option
COMPASS_EMOJI = "\U0001F9ED"       # 🧭  footer icon
MODE_NAMES = {"nav": "Nav Menu", "select": "Select Menu", "buttons": "Button Menu"}


class HelpView(LayoutView):
    """Home page + one page per category.

    Three ways to browse (default is the Select Menu):
      * select  - "Browse a category" dropdown
      * buttons - one button per category
      * nav     - Prev / Next
    """

    def __init__(self, bot: commands.Bot, author: discord.Member, prefix: str | None = None):
        super().__init__(timeout=180)
        self.bot = bot
        self.author = author
        self.prefix = prefix or DEFAULT_PREFIX
        self.message = None
        self.page: str | None = None        # None = home, otherwise a category name
        self.mode = "select"                # select | buttons | nav
        self._render()

    # ───────────────────────── helpers ─────────────────────────
    @property
    def _cats(self) -> list[str]:
        return list(CATEGORY_COMMANDS.keys())

    def _btn(self, label, callback, *, emoji=None, style=discord.ButtonStyle.secondary):
        b = Button(label=label, style=style, emoji=_safe_emoji(emoji) if emoji else None)
        b.callback = callback
        return b

    def _footer(self) -> str:
        where = "Home" if self.page is None else self.page
        return f"-# {COMPASS_EMOJI} {where} • {MODE_NAMES[self.mode]}"

    def _header_and_body(self) -> list:
        if self.page is None:
            top = (
                f"## Hey, I'm {BOT_NAME}\n"
                f"-# Total Cmds: **{_total_commands()}**  •  My Prefix is `{self.prefix}`"
            )
            if self.mode == "buttons":
                text = f"{top}\n\n> Pick a category to see its full command list."
            else:
                lines = "\n".join(f"{d['emoji']}  **{name}**" for name, d in CATEGORY_COMMANDS.items())
                text = f"{top}\n\n> Pick a category to see its full command list.\n\n{lines}"
            return [Section(
                TextDisplay(text),
                accessory=Thumbnail(
                    media=discord.UnfurledMediaItem(url=self.bot.user.display_avatar.url),
                    description=BOT_NAME,
                ),
            )]
        data = CATEGORY_COMMANDS[self.page]
        head = f"## {data['emoji']}  {self.page}"
        if data.get("description"):
            head += f"\n-# {data['description']}"
        body = _build_sections_text(data["sections"])
        # Discord allows 4000 chars of text in total per message (footer included)
        limit = 3800
        if len(head) + len(body) + 2 > limit:
            body = body[:limit - len(head) - 25].rstrip() + "\n\n*... and more*"
        # head + body live in ONE text block to keep the container's child count low
        return [TextDisplay(f"{head}\n\n{body}")]

    def _select_row(self) -> ActionRow:
        options = [SelectOption(
            label="Browse a category", value=HOME_VALUE,
            description="Go back to the home page",
            emoji=_safe_emoji(BROWSE_EMOJI),
            default=(self.page is None),
        )]
        for name, d in CATEGORY_COMMANDS.items():
            options.append(SelectOption(
                label=name, value=name,
                description=d.get("dropdown_desc", f"Get all {name} commands")[:100],
                emoji=_safe_emoji(d["emoji"]),
                default=(name == self.page),
            ))
        dd = Select(placeholder="Browse a category", min_values=1, max_values=1, options=options[:25])
        dd.callback = self.on_select
        return ActionRow(dd)

    def _copy_rows(self) -> list[ActionRow]:
        """One 'Copy a command' dropdown per 25 commands of the open category.

        Picking a command posts ONLY that command (with prefix) in a private
        code block, so it can be copied with one tap / the code-block Copy button.
        """
        if self.page is None:
            return []
        cmds: list[str] = []
        for sec in CATEGORY_COMMANDS[self.page]["sections"]:
            for c in sec["commands"]:
                if c not in cmds:
                    cmds.append(c)
        chunks = [cmds[i:i + 25] for i in range(0, len(cmds), 25)]
        rows = []
        for n, chunk in enumerate(chunks, 1):
            tag = f" ({n}/{len(chunks)})" if len(chunks) > 1 else ""
            sel = Select(
                placeholder=f"📋 Copy a command{tag}",
                min_values=1, max_values=1,
                options=[SelectOption(label=f"{self.prefix}{c}"[:100], value=c[:100]) for c in chunk],
            )
            sel.callback = self.on_copy
            rows.append(ActionRow(sel))
        return rows

    async def on_copy(self, interaction: discord.Interaction):
        value = interaction.data.get("values", [None])[0]
        if not value:
            return
        # re-render so the same command can be picked again later
        self._render()
        await interaction.response.edit_message(view=self)
        await interaction.followup.send(f"```\n{self.prefix}{value}\n```", ephemeral=True)

    def _button_rows(self) -> list[ActionRow]:
        rows, cur = [], []
        for name, d in CATEGORY_COMMANDS.items():
            style = discord.ButtonStyle.primary if name == self.page else discord.ButtonStyle.secondary
            cur.append(self._btn(name[:80], self._make_goto(name), emoji=d["emoji"], style=style))
            if len(cur) == 5:
                rows.append(ActionRow(*cur))
                cur = []
        if cur:
            rows.append(ActionRow(*cur))
        return rows

    def _switch_row(self) -> ActionRow:
        """Mode switchers: always the two modes you are NOT in, plus an icon-only Home button."""
        btns = []
        if self.mode != "select":
            btns.append(self._btn("Select Menu", self.on_mode_select, emoji=_EMGR["NAV_MENU"]))
        if self.mode != "buttons":
            btns.append(self._btn("Button Menu", self.on_mode_buttons, emoji=_EMGR["NAV_GRID"]))
        if self.mode != "nav":
            btns.append(self._btn("Nav Menu", self.on_mode_nav, emoji=_EMGR["NAV_MENU"]))
        btns.append(self._btn(None, self.on_home, emoji=_EMGR["NAV_HOME"]))
        return ActionRow(*btns)

    def _render(self):
        items = self._header_and_body()
        items.append(Separator())
        items.extend(self._copy_rows())
        if self.mode == "select":
            items.append(self._select_row())
        elif self.mode == "buttons":
            items.extend(self._button_rows())
        else:
            items.append(ActionRow(
                self._btn("Prev", self.on_prev, emoji=_EMGR["NAV_PREV"]),
                self._btn("Next", self.on_next, emoji=_EMGR["NAV_NEXT"]),
                self._btn("Close", self.on_close, style=discord.ButtonStyle.danger),
            ))
        items.append(self._switch_row())
        items.append(Separator())
        items.append(TextDisplay(self._footer()))
        self.clear_items()
        self.add_item(_make_container(*items))

    async def _redraw(self, interaction: discord.Interaction):
        self._render()
        await interaction.response.edit_message(view=self)

    def _make_goto(self, name: str):
        async def cb(interaction: discord.Interaction):
            self.page = name
            await self._redraw(interaction)
        return cb

    # ───────────────────────── callbacks ─────────────────────────
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author.id:
            await interaction.response.send_message(
                "This help menu isn't for you. Run the `help` command yourself.", ephemeral=True)
            return False
        return True

    async def on_select(self, interaction: discord.Interaction):
        value = interaction.data.get("values", [None])[0]
        if value == HOME_VALUE:
            self.page = None
        elif value in CATEGORY_COMMANDS:
            self.page = value
        await self._redraw(interaction)

    async def on_prev(self, interaction: discord.Interaction):
        cats = self._cats
        self.page = cats[-1] if self.page is None else (cats[cats.index(self.page) - 1] if self.page != cats[0] else None)
        await self._redraw(interaction)

    async def on_next(self, interaction: discord.Interaction):
        cats = self._cats
        if self.page is None:
            self.page = cats[0]
        else:
            i = cats.index(self.page) + 1
            self.page = cats[i] if i < len(cats) else None
        await self._redraw(interaction)

    async def on_mode_select(self, interaction: discord.Interaction):
        self.mode = "select"
        await self._redraw(interaction)

    async def on_mode_buttons(self, interaction: discord.Interaction):
        self.mode = "buttons"
        await self._redraw(interaction)

    async def on_mode_nav(self, interaction: discord.Interaction):
        self.mode = "nav"
        await self._redraw(interaction)

    async def on_home(self, interaction: discord.Interaction):
        self.page = None
        await self._redraw(interaction)

    async def on_close(self, interaction: discord.Interaction):
        try:
            await interaction.response.defer()
            await interaction.message.delete()
        except Exception as e:
            print(f"Error in help close: {e}")
        self.stop()

    async def on_timeout(self):
        try:
            if self.message:
                await self.message.delete()
        except Exception:
            pass


class HelpCog(commands.Cog):

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.logger = logging.getLogger(__name__)
        bot.remove_command("help")

    @commands.command(name="help", aliases=["h", "menu"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def help_command(self, ctx: commands.Context):
        try:
            view = HelpView(self.bot, ctx.author, ctx.prefix)
            msg = await ctx.send(view=view)
            view.message = msg
            self.logger.info(
                f"Help used by {ctx.author} ({ctx.author.id}) in "
                f"{ctx.guild.name if ctx.guild else 'DM'}"
            )
        except Exception as error:
            self.logger.error(f"Help command error: {error}", exc_info=True)
            try:
                await ctx.send("An error occurred while loading the help menu.")
            except Exception:
                pass


async def setup(bot):
    await bot.add_cog(HelpCog(bot))
