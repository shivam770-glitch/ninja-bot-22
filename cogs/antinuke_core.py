from __future__ import annotations

import logging
import time

import discord
from discord.ext import commands

from utils.antinuke import (
    FILTERS,
    add_extra_owner,
    clear_extra_owners,
    get_extra_owners,
    get_settings,
    get_whitelisted,
    init_db,
    is_extra_owner,
    list_filters,
    remove_extra_owner,
    set_enabled,
    set_filter,
    set_log_channel,
    set_punishment,
)
from utils.ui import confirmation_prompt
from XEON.emojis import E, partial


class SecurityAccessDenied(commands.CheckFailure):
    """Raised by the access checks; main.py shows .user_message to the user."""

    def __init__(self, user_message: str):
        super().__init__(user_message)
        self.user_message = user_message


# Only the server owner and the server's extra owners may manage Antinuke settings
# and the whitelist. Manage Server / Administrator permissions are NOT enough.
async def _security_manager(ctx: commands.Context) -> bool:
    if ctx.guild is None:
        return False
    if ctx.author.id == ctx.guild.owner_id:
        return True
    if await is_extra_owner(ctx.guild.id, ctx.author.id):
        return True
    raise SecurityAccessDenied(
        "Only the **server owner** or a **server extra owner** can use this command."
    )


def security_manager():
    return commands.check(_security_manager)


async def _owner_only_check(ctx: commands.Context) -> bool:
    if ctx.guild is None:
        return False
    if ctx.author.id == ctx.guild.owner_id:
        return True
    raise SecurityAccessDenied("Only the **server owner** can enable or disable Antinuke.")


def owner_only():
    """Antinuke enable / disable / wizard: server owner only."""
    return commands.check(_owner_only_check)


async def _is_server_owner(ctx: commands.Context) -> bool:
    if ctx.guild is not None and ctx.author.id == ctx.guild.owner_id:
        return True
    await ctx.send("Only the server owner can change extra owners or select auto-ban.")
    return False


LOGGER = logging.getLogger(__name__)

GUARDIAN_ROLE_NAME = "Server Guardian"
GUARDIAN_ROLE_COLOR = discord.Color.gold()
_GUARDIAN_COOLDOWN_SECONDS = 15.0
_guardian_last_run: dict[int, float] = {}


def _find_guardian_role(guild: discord.Guild) -> discord.Role | None:
    for role in guild.roles:
        if role.name.lower() == GUARDIAN_ROLE_NAME.lower() and not role.managed:
            return role
    return None


def _top_other_role(me: discord.Member, guardian: discord.Role | None) -> discord.Role | None:
    """The bot's highest role that is not the Guardian role (e.g. its integration role)."""
    others = [r for r in me.roles if not r.is_default() and (guardian is None or r.id != guardian.id)]
    return max(others) if others else None


def _guardian_is_healthy(guild: discord.Guild, guardian: discord.Role | None) -> bool:
    """Administrator on, worn by the bot, and sitting right under the bot's top role."""
    me = guild.me
    if guardian is None or me is None:
        return False
    if not guardian.permissions.administrator or guardian not in me.roles:
        return False
    top = _top_other_role(me, guardian)
    if top is None:
        return True
    return guardian.position >= top.position - 1


async def ensure_guardian_role(guild: discord.Guild) -> tuple[discord.Role | None, str]:
    """Server Guardian: created with Administrator, worn by the bot itself and kept at the top.

    Discord never lets a bot place a role above its own highest role, so "top" means
    directly below the bot's top role. Returns (role, status_message).
    """
    me = guild.me
    if me is None:
        return None, "Bot member not found in this server."
    if not me.guild_permissions.manage_roles:
        return None, "Give the bot **Manage Roles** so it can create the Server Guardian role."

    role = _find_guardian_role(guild)
    notes: list[str] = []
    try:
        if role is None:
            role = await guild.create_role(
                name=GUARDIAN_ROLE_NAME,
                color=GUARDIAN_ROLE_COLOR,
                hoist=True,
                permissions=discord.Permissions(administrator=True),
                reason="Antinuke enabled: creating Server Guardian role",
            )
        elif not role.permissions.administrator:
            await role.edit(
                permissions=discord.Permissions(administrator=True),
                reason="Antinuke: Server Guardian must keep Administrator",
            )

        if role not in me.roles:
            await me.add_roles(role, reason="Antinuke: the bot wears the Server Guardian role")

        top = _top_other_role(me, role)
        if top is not None:
            target = top.position - 1
            if target < 1:
                notes.append("Move the bot's role higher so the Guardian role can sit above others.")
            elif role.position != target:
                await role.edit(
                    position=target,
                    reason="Antinuke: keep Server Guardian role at the top",
                )
    except discord.Forbidden:
        return role, (
            "Missing permission/hierarchy for the Server Guardian role. The bot needs "
            "**Administrator** itself (to give it to the role) and **Manage Roles**, "
            "with its own role above the Guardian role."
        )
    except discord.HTTPException:
        LOGGER.warning("Could not set up Server Guardian role", exc_info=True)
        return role, "Discord rejected the Server Guardian role setup. Try again."
    text = f"{E['GUARDIAN']} {role.mention} (Administrator) is worn by the bot and sits at the top."
    if notes:
        text += " " + " ".join(notes)
    return role, text


def _embed(title: str, description: str, *, color: discord.Color | None = None):
    return discord.Embed(
        title=title,
        description=description,
        color=color or discord.Color.dark_teal(),
    )


_DASHBOARD_FILTERS = (
    ("Anti Ban", ("member_ban",)),
    ("Anti Unban", ("member_unban",)),
    ("Anti Kick", ("member_kick",)),
    ("Anti Bot Add", ("bot_add",)),
    ("Anti Invite Create", ("invite_create",)),
    ("Anti Channel Create", ("channel_create",)),
    ("Anti Channel Delete", ("channel_delete",)),
    ("Anti Channel Update", ("channel_update",)),
    ("Anti Role Create", ("role_create",)),
    ("Anti Role Delete", ("role_delete",)),
    ("Anti Role Update", ("role_update",)),
    ("Anti Member Role Update", ("member_role_update",)),
    ("Anti Emoji/Sticker Create", ("emoji_create", "sticker_create")),
    ("Anti Emoji/Sticker Delete", ("emoji_delete", "sticker_delete")),
    ("Anti Emoji/Sticker Update", ("emoji_update", "sticker_update")),
    ("Anti Everyone/Here Ping", ("mention_everyone",)),
    ("Anti Role Ping", ("role_ping",)),
    ("Anti Integration Changes", ("integration_update",)),
    ("Anti Guild Update", ("guild_update",)),
    ("Anti Webhook Create/Delete/Update", ("webhook_update",)),
)


def _dashboard_embed(
    guild: discord.Guild,
    settings: dict,
    filters: dict[str, bool],
    extra_owners: list[int],
    whitelisted_count: int,
    guardian_role: discord.Role | None = None,
) -> discord.Embed:
    enabled = settings["enabled"]
    color = discord.Color.green() if enabled else discord.Color.dark_grey()
    owner_text = (
        ", ".join(f"<@{user_id}>" for user_id in extra_owners[:8])
        if extra_owners
        else "Not Configured"
    )
    if len(extra_owners) > 8:
        owner_text += f" and {len(extra_owners) - 8} more"

    feature_lines = []
    for label, keys in _DASHBOARD_FILTERS:
        states = [filters.get(key, True) for key in keys]
        # Master switch off -> every feature shows a cross.
        if not enabled:
            marker = E["AN_OFF"]
        elif all(states):
            marker = E["AN_ON"]
        elif any(states):
            marker = E["AN_PARTIAL"]
            label += " (partially enabled)"
        else:
            marker = E["AN_OFF"]
        feature_lines.append(f"{marker} {label}")

    punishment = settings["punishment"]
    response = "60-minute timeout" if punishment == "timeout" else "server ban"
    channel_id = settings["log_channel_id"]
    log_channel = f"<#{channel_id}>" if channel_id else "Not Configured"
    embed = discord.Embed(
        title=f"{E['SHIELD']} Antinuke Configuration",
        description=(
            f"**Status →** {E['AN_ON'] if enabled else E['AN_OFF']} `{'Enabled' if enabled else 'Disabled'}`\n"
            f"**Extra Owners →** {owner_text}\n"
            f"**Whitelist →** `{whitelisted_count} member(s)`\n"
            f"**Guardian Role →** {E['GUARDIAN']} {guardian_role.mention if guardian_role else '`Not created`'}"
        ),
        color=color,
    )
    # Discord limits one embed field to 1024 chars; custom emojis make each
    # line long, so split the features into chunks that always fit.
    chunks: list[list[str]] = [[]]
    size = 0
    for line in feature_lines:
        if size + len(line) + 1 > 1000:
            chunks.append([])
            size = 0
        chunks[-1].append(line)
        size += len(line) + 1
    for index, chunk in enumerate(chunks):
        embed.add_field(
            name="Security Features" if index == 0 else "\u200b",
            value="\n".join(chunk),
            inline=False,
        )
    embed.add_field(
        name="Response & Logging",
        value=f"**Response:** {response}\n**Log channel:** {log_channel}",
        inline=False,
    )
    me = guild.me
    perms = me.guild_permissions if me else None
    needed = (
        ("view_audit_log", "View Audit Log"),
        ("ban_members", "Ban Members"),
        ("kick_members", "Kick Members"),
        ("moderate_members", "Timeout Members"),
        ("manage_roles", "Manage Roles"),
        ("manage_channels", "Manage Channels"),
        ("manage_guild", "Manage Server"),
        ("manage_webhooks", "Manage Webhooks"),
        ("manage_messages", "Manage Messages"),
    )
    missing = [label for attr, label in needed if perms is None or not getattr(perms, attr, False)]
    if missing:
        embed.add_field(
            name=f"{E['AN_WARN']} Bot permissions missing",
            value=(
                ", ".join(missing)
                + "\nWithout these the bot cannot detect or stop every action. "
                "Give the bot Administrator or enable them, and keep its role above others."
            ),
            inline=False,
        )
    if me is not None:
        higher = [
            role
            for role in guild.roles
            if not role.is_default() and role.position > me.top_role.position
        ]
        if higher:
            embed.add_field(
                name=f"{E['AN_WARN']} Bot role is not at the top",
                value=(
                    f"{len(higher)} role(s) sit above the bot's highest role. "
                    "The bot cannot punish or revert anyone holding those roles. "
                    "Drag the bot's role to the very top of Server Settings → Roles."
                ),
                inline=False,
            )
    embed.set_footer(
        text="Automatic actions require a matching, recent Discord audit-log entry."
    )
    return embed


async def _can_manage_interaction(interaction: discord.Interaction) -> bool:
    guild = interaction.guild
    if guild is None:
        return False
    if interaction.user.id == guild.owner_id:
        return True
    return await is_extra_owner(guild.id, interaction.user.id)


async def _send_dashboard(ctx: commands.Context, bot: commands.Bot) -> None:
    guild = ctx.guild
    settings = await get_settings(guild.id)
    filters = await list_filters(guild.id)
    extra_owners = await get_extra_owners(guild.id)
    whitelisted_count = len(await get_whitelisted(guild.id))
    await ctx.send(
        embed=_dashboard_embed(
            guild, settings, filters, extra_owners, whitelisted_count,
            _find_guardian_role(guild),
        ),
        view=AntinukeDashboardView(bot),
        allowed_mentions=discord.AllowedMentions.none(),
    )


async def _prime_integration_snapshot(bot: commands.Bot, guild: discord.Guild) -> None:
    module = bot.get_cog("AntinukeModules")
    if module is not None:
        await module._cache_integrations(guild)


class AntinukeDashboardView(discord.ui.View):
    """Interactive status panel; every setting action is permission-checked."""

    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=600)
        self.bot = bot

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if await _can_manage_interaction(interaction):
            return True
        await interaction.response.send_message(
            "Only the server owner or an extra owner can use this panel.",
            ephemeral=True,
        )
        return False

    async def _refresh(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        settings = await get_settings(guild.id)
        filters = await list_filters(guild.id)
        extra_owners = await get_extra_owners(guild.id)
        whitelisted_count = len(await get_whitelisted(guild.id))
        await interaction.response.edit_message(
            embed=_dashboard_embed(
                guild, settings, filters, extra_owners, whitelisted_count,
                _find_guardian_role(guild),
            ),
            view=AntinukeDashboardView(self.bot),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @discord.ui.button(
        label="Enable",
        emoji=partial("AN_ON"),
        style=discord.ButtonStyle.success,
        custom_id="antinuke:dashboard:enable",
    )
    async def enable_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        if interaction.user.id != interaction.guild.owner_id:
            return await interaction.response.send_message(
                "Only the server owner can enable Antinuke.", ephemeral=True
            )
        await interaction.response.defer()
        await set_enabled(interaction.guild.id, True)
        await _prime_integration_snapshot(self.bot, interaction.guild)
        _, note = await ensure_guardian_role(interaction.guild)
        guild = interaction.guild
        settings = await get_settings(guild.id)
        filters = await list_filters(guild.id)
        extra_owners = await get_extra_owners(guild.id)
        whitelisted_count = len(await get_whitelisted(guild.id))
        await interaction.edit_original_response(
            embed=_dashboard_embed(
                guild, settings, filters, extra_owners, whitelisted_count,
                _find_guardian_role(guild),
            ),
            view=AntinukeDashboardView(self.bot),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        await interaction.followup.send(note, ephemeral=True)

    @discord.ui.button(
        label="Disable",
        emoji=partial("AN_OFF"),
        style=discord.ButtonStyle.secondary,
        custom_id="antinuke:dashboard:disable",
    )
    async def disable_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        if interaction.user.id != interaction.guild.owner_id:
            return await interaction.response.send_message(
                "Only the server owner can disable Antinuke.", ephemeral=True
            )
        await set_enabled(interaction.guild.id, False)
        await self._refresh(interaction)

    @discord.ui.button(
        label="Extra Owners",
        style=discord.ButtonStyle.secondary,
        custom_id="antinuke:dashboard:extra-owners",
    )
    async def extra_owners_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        if interaction.user.id != interaction.guild.owner_id:
            return await interaction.response.send_message(
                "Only the server owner can manage extra owners.",
                ephemeral=True,
            )
        owners = await get_extra_owners(interaction.guild.id)
        body = (
            "\n".join(f"• <@{user_id}> (`{user_id}`)" for user_id in owners[:30])
            if owners
            else "No extra owners are configured."
        )
        body += (
            "\n\nUse `extraowner set @member` to add one, "
            "`extraowner reset @member` to remove one, "
            "or `extraowner clear` to remove all."
        )
        await interaction.response.send_message(
            embed=_embed("Extra Owners", body),
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


class AntinukeCore(commands.Cog):
    """Server-scoped antinuke setup and access-control commands."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.hybrid_group(name="antinuke", invoke_without_command=True)
    @commands.guild_only()
    async def antinuke(self, ctx: commands.Context):
        await _send_dashboard(ctx, self.bot)

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role):
        await self._keep_guardian_on_top(role.guild)

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role):
        if (
            before.position != after.position
            or before.permissions != after.permissions
            or before.name != after.name
        ):
            await self._keep_guardian_on_top(after.guild)

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        await self._keep_guardian_on_top(role.guild)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if self.bot.user and after.id == self.bot.user.id and before.roles != after.roles:
            await self._keep_guardian_on_top(after.guild)

    async def _keep_guardian_on_top(self, guild: discord.Guild) -> None:
        settings = await get_settings(guild.id)
        if not settings["enabled"]:
            return
        if guild.me is None or _guardian_is_healthy(guild, _find_guardian_role(guild)):
            return
        now = time.monotonic()
        if now - _guardian_last_run.get(guild.id, 0.0) < _GUARDIAN_COOLDOWN_SECONDS:
            return
        _guardian_last_run[guild.id] = now
        await ensure_guardian_role(guild)

    @antinuke.command(name="panel", aliases=["status", "config"])
    @security_manager()
    async def panel(self, ctx: commands.Context):
        await _send_dashboard(ctx, self.bot)

    @antinuke.command(name="help")
    async def antinuke_help(self, ctx: commands.Context):
        await ctx.send(
            embed=_embed(
                "Antinuke commands",
                (
                    "`antinuke enable` / `antinuke disable` — server owner only\n"
                    "`antinuke wizard` — enable all supported filters\n"
                    "`antinuke guardian` — create/refresh the Server Guardian role\n"
                    "`antinuke filters` — list event filters\n"
                    "`antinuke filter <name> <on|off>` — change one filter\n"
                    "`antinuke logs #channel` — set the security log channel\n"
                    "`antinuke punishment <timeout|ban>` — choose the response\n"
                    "`whitelist add @member` — manage shared Antinuke/AutoMod bypasses\n"
                    "`extraowner set|reset|view|clear`"
                ),
            )
        )

    @antinuke.command(name="enable")
    @owner_only()
    async def enable(self, ctx: commands.Context):
        await set_enabled(ctx.guild.id, True)
        await _prime_integration_snapshot(self.bot, ctx.guild)
        _, note = await ensure_guardian_role(ctx.guild)
        await _send_dashboard(ctx, self.bot)
        await ctx.send(note, allowed_mentions=discord.AllowedMentions.none())

    @antinuke.command(name="disable")
    @owner_only()
    async def disable(self, ctx: commands.Context):
        await set_enabled(ctx.guild.id, False)
        await _send_dashboard(ctx, self.bot)

    @antinuke.command(name="guardian")
    @security_manager()
    async def guardian(self, ctx: commands.Context):
        """Create the Server Guardian role (if missing) and move it to the top."""
        _, note = await ensure_guardian_role(ctx.guild)
        await ctx.send(
            embed=_embed(f"{E['GUARDIAN']} Server Guardian", note),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @antinuke.command(name="wizard")
    @owner_only()
    async def wizard(self, ctx: commands.Context):
        await set_enabled(ctx.guild.id, True)
        for filter_name in FILTERS:
            await set_filter(ctx.guild.id, filter_name, True)
        await _prime_integration_snapshot(self.bot, ctx.guild)
        _, note = await ensure_guardian_role(ctx.guild)
        await _send_dashboard(ctx, self.bot)
        await ctx.send(note, allowed_mentions=discord.AllowedMentions.none())

    @antinuke.command(name="filters")
    @security_manager()
    async def filters(self, ctx: commands.Context):
        states = await list_filters(ctx.guild.id)
        lines = [
            f"`{name}` — {'on' if states[name] else 'off'} · {label}"
            for name, label in FILTERS.items()
        ]
        await ctx.send(embed=_embed("Antinuke filters", "\n".join(lines)))

    @antinuke.command(name="filter")
    @security_manager()
    async def filter(
        self,
        ctx: commands.Context,
        name: str,
        state: str,
    ):
        key = name.lower().replace("-", "_")
        value = state.lower()
        if key not in FILTERS:
            return await ctx.send(
                embed=_embed(
                    "Unknown filter",
                    "Use `antinuke filters` to see valid names.",
                    color=discord.Color.red(),
                )
            )
        if value not in {"on", "off", "enable", "disable"}:
            return await ctx.send("Choose `on` or `off`.")
        enabled = value in {"on", "enable"}
        await set_filter(ctx.guild.id, key, enabled)
        await ctx.send(
            embed=_embed(
                "Filter updated",
                f"`{key}` is now **{'on' if enabled else 'off'}**.",
            )
        )

    @antinuke.command(name="logs")
    @security_manager()
    async def logs(
        self,
        ctx: commands.Context,
        channel: discord.TextChannel,
    ):
        if channel.guild.id != ctx.guild.id:
            return await ctx.send("Choose a text channel in this server.")
        await set_log_channel(ctx.guild.id, channel.id)
        await ctx.send(
            embed=_embed("Antinuke logs set", f"Security events will be sent to {channel.mention}.")
        )

    @antinuke.command(name="punishment")
    @security_manager()
    async def punishment(self, ctx: commands.Context, mode: str):
        if not await _is_server_owner(ctx):
            return
        mode = mode.lower()
        if mode not in {"timeout", "ban"}:
            return await ctx.send("Choose `timeout` or `ban`.")
        await set_punishment(ctx.guild.id, mode)
        explanation = (
            "Executors will receive a 60-minute timeout when the bot can apply it."
            if mode == "timeout"
            else "Executors will be banned when an event is verified and they are not exempt."
        )
        await ctx.send(
            embed=_embed(
                "Antinuke response updated",
                f"Response set to **{mode}**. {explanation}",
                color=discord.Color.orange() if mode == "ban" else discord.Color.green(),
            )
        )

    @commands.group(name="extraowner", invoke_without_command=True)
    @commands.guild_only()
    async def extraowner(self, ctx: commands.Context):
        await ctx.send(
            embed=_embed(
                "Extra owner",
                "Only the server owner can manage extra owners. Use "
                "`extraowner set @member`, `extraowner reset @member`, "
                "`extraowner view`, or `extraowner clear`.",
            )
        )

    @extraowner.command(name="set")
    async def extraowner_set(self, ctx: commands.Context, member: discord.Member):
        if not await _is_server_owner(ctx):
            return
        if member.id in {ctx.guild.owner_id, self.bot.user.id}:
            return await ctx.send("The server owner and bot cannot be extra owners.")
        await add_extra_owner(ctx.guild.id, member.id, ctx.author.id)
        await ctx.send(
            embed=_embed("Extra owner added", f"{member.mention} can manage antinuke settings."),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @extraowner.command(name="reset")
    async def extraowner_reset(self, ctx: commands.Context, member: discord.Member):
        if not await _is_server_owner(ctx):
            return
        removed = await remove_extra_owner(ctx.guild.id, member.id)
        message = (
            f"Removed {member.mention} from extra owners."
            if removed
            else f"{member.mention} was not an extra owner."
        )
        await ctx.send(
            embed=_embed("Extra owners updated", message),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @extraowner.command(name="view")
    async def extraowner_view(self, ctx: commands.Context):
        if not await _is_server_owner(ctx):
            return
        owners = await get_extra_owners(ctx.guild.id)
        body = (
            "\n".join(f"• <@{user_id}> (`{user_id}`)" for user_id in owners[:40])
            if owners
            else "No extra owners are set."
        )
        await ctx.send(
            embed=_embed("Extra owners", body),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @extraowner.command(name="clear")
    async def extraowner_clear(self, ctx: commands.Context):
        if not await _is_server_owner(ctx):
            return
        if not await confirmation_prompt(ctx, self.bot.user):
            return
        count = await clear_extra_owners(ctx.guild.id)
        await ctx.send(embed=_embed("Extra owners cleared", f"Removed {count} extra owner(s)."))


async def setup(bot: commands.Bot):
    await init_db()
    await bot.add_cog(AntinukeCore(bot))

