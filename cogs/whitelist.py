"""One shared, feature-scoped member whitelist for Antinuke and AutoMod."""
from __future__ import annotations

import discord
from discord.ext import commands

from cogs.antinuke_core import _can_manage_interaction, security_manager
from utils.antinuke import (
    WHITELIST_FEATURES,
    add_whitelisted,
    clear_whitelist,
    get_whitelisted,
    get_whitelisted_features,
    remove_whitelisted,
)
from utils.ui import confirmation_prompt
from XEON.emojis import E, partial

NO_PING = discord.AllowedMentions.none()
FEATURE_LABELS = dict(WHITELIST_FEATURES)
FEATURE_KEYS = tuple(FEATURE_LABELS)
ALL_FEATURES_VALUE = "__all__"


def _quote(lines: list[str]) -> str:
    """Discord block-quote (the vertical bar next to the list)."""
    return "\n".join(f"> {line}" for line in lines)


def _whitelist_embed(
    guild: discord.Guild,
    user_id: int,
    enabled_features: set[str],
    bot: commands.Bot,
    hint: str | None = None,
) -> discord.Embed:
    member = guild.get_member(user_id)
    mention = member.mention if member else f"<@{user_id}>"
    if not enabled_features:
        status = "No Bypasses (Not Whitelisted)"
    else:
        suffix = "" if len(enabled_features) == 1 else "s"
        status = f"{len(enabled_features)} Feature{suffix}"

    embed = discord.Embed(
        title=f"{E['AN_SHIELD']} AntiNuke Whitelist Settings",
        description=(
            f"**Target →** {mention} (`{user_id}`)\n"
            f"**Status →** `{status}`\n\n"
            f"{E['AN_WARN']} __**Permissions**__\n\u200b"
            + (f"\n{hint}\n\u200b" if hint else "")
        ),
        color=discord.Color.dark_grey() if not enabled_features else discord.Color.dark_teal(),
    )
    for keys in (FEATURE_KEYS[:10], FEATURE_KEYS[10:]):
        lines = [
            f"{E['AN_ON'] if key in enabled_features else E['AN_OFF']} {FEATURE_LABELS[key]}"
            for key in keys
        ]
        embed.add_field(name="\u200b", value=_quote(lines), inline=False)
    if bot.user:
        embed.set_thumbnail(url=bot.user.display_avatar.url)
        embed.set_footer(
            text="Supra Antinuke systems • shared with AutoMod",
            icon_url=bot.user.display_avatar.url,
        )
    else:
        embed.set_footer(text="Supra Antinuke systems • shared with AutoMod")
    embed.timestamp = discord.utils.utcnow()
    return embed


async def _save_and_refresh(
    interaction: discord.Interaction,
    bot: commands.Bot,
    guild_id: int,
    user_id: int,
    features: set[str],
) -> None:
    """Store the exact feature set, then redraw the embed + controls."""
    await add_whitelisted(
        guild_id,
        user_id,
        interaction.user.id,
        features=tuple(key for key in FEATURE_KEYS if key in features),
    )
    enabled = await get_whitelisted_features(guild_id, user_id)
    await interaction.response.edit_message(
        embed=_whitelist_embed(interaction.guild, user_id, enabled, bot),
        view=WhitelistSettingsView(bot, guild_id, user_id, enabled),
        allowed_mentions=NO_PING,
    )


BOT_WL_DENIED = (
    "**Bots can't be whitelisted by extra owners.** Only the **server owner** can give a "
    "bot a bypass; every other bot is always monitored and removed on a violation."
)


def _bot_whitelist_blocked(guild: discord.Guild, member, actor_id: int) -> bool:
    """True when `member` is a bot and `actor_id` is not the server owner."""
    return bool(getattr(member, "bot", False)) and actor_id != guild.owner_id


class WhitelistSettingsView(discord.ui.View):
    """Compact controls: the embed shows the state, the menu only *toggles*.

    Options are never pre-selected (selected options would be drawn as a huge
    wall of chips on mobile); each option says whether it is ON or OFF instead.
    """

    def __init__(
        self,
        bot: commands.Bot,
        guild_id: int,
        user_id: int,
        enabled_features: set[str],
    ):
        super().__init__(timeout=600)
        self.bot = bot
        self.guild_id = guild_id
        self.user_id = user_id

        all_on = len(enabled_features) >= len(FEATURE_KEYS)
        options = [
            discord.SelectOption(
                label="All Features",
                value=ALL_FEATURES_VALUE,
                description=(
                    "Turn ALL features off" if all_on
                    else f"Turn all {len(FEATURE_KEYS)} features on"
                ),
                emoji=partial("AN_OFF" if all_on else "AN_ON"),
            )
        ]
        for key in FEATURE_KEYS:
            on = key in enabled_features
            options.append(
                discord.SelectOption(
                    label=FEATURE_LABELS[key],
                    value=key,
                    description="ON - select to turn off" if on else "OFF - select to turn on",
                    emoji=partial("AN_ON" if on else "AN_OFF"),
                )
            )
        self.add_item(
            WhitelistFeatureSelect(
                bot,
                guild_id,
                user_id,
                min_values=1,
                max_values=len(options),
                placeholder="Pick features to toggle on / off",
                options=options,
            )
        )

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        target = interaction.guild.get_member(self.user_id) if interaction.guild else None
        if _bot_whitelist_blocked(interaction.guild, target, interaction.user.id):
            await interaction.response.send_message(BOT_WL_DENIED, ephemeral=True)
            return False
        if await _can_manage_interaction(interaction):
            return True
        await interaction.response.send_message(
            "Only the server owner or an extra owner can change whitelist settings.",
            ephemeral=True,
        )
        return False

    @discord.ui.button(
        label="Enable All",
        emoji=partial("AN_ON"),
        style=discord.ButtonStyle.success,
        row=1,
    )
    async def enable_all(self, interaction: discord.Interaction, button: discord.ui.Button):
        await _save_and_refresh(
            interaction, self.bot, self.guild_id, self.user_id, set(FEATURE_KEYS)
        )

    @discord.ui.button(
        label="Disable All",
        emoji=partial("AN_OFF"),
        style=discord.ButtonStyle.secondary,
        row=1,
    )
    async def disable_all(self, interaction: discord.Interaction, button: discord.ui.Button):
        await _save_and_refresh(
            interaction, self.bot, self.guild_id, self.user_id, set()
        )


class WhitelistFeatureSelect(discord.ui.Select):
    def __init__(
        self,
        bot: commands.Bot,
        guild_id: int,
        user_id: int,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.bot = bot
        self.guild_id = guild_id
        self.user_id = user_id

    async def callback(self, interaction: discord.Interaction) -> None:
        current = await get_whitelisted_features(self.guild_id, self.user_id)
        picked = set(self.values)
        if ALL_FEATURES_VALUE in picked:
            # "All Features": everything on, or everything off if it already is.
            new = set() if len(current) >= len(FEATURE_KEYS) else set(FEATURE_KEYS)
        else:
            new = current ^ picked            # toggle each picked feature
        await _save_and_refresh(interaction, self.bot, self.guild_id, self.user_id, new)


class Whitelist(commands.Cog):
    """Shared, feature-scoped whitelist for Antinuke and AutoMod."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.group(name="whitelist", aliases=["wl", "whitelisted"], invoke_without_command=True)
    @commands.guild_only()
    @security_manager()
    async def whitelist(self, ctx: commands.Context):
        prefix = ctx.prefix
        member = None
        if ctx.message.mentions:
            member = ctx.message.mentions[0]
        if member is not None:
            return await self._start_add(ctx, member)

        await ctx.send(
            embed=discord.Embed(
                title="Security Whitelist",
                description=(
                    f"`{prefix}whitelist @member` or `{prefix}wl @member` — open the feature select menu\n"
                    f"`{prefix}whitelist add <@member>` — open the feature select menu\n"
                    f"`{prefix}whitelist settings <@member>` — edit feature bypasses\n"
                    f"`{prefix}whitelist remove <@member>` — remove one member\n"
                    f"`{prefix}whitelist list` — show members and enabled feature counts\n"
                    f"`{prefix}whitelist reset` — clear the shared member whitelist\n\n"
                    "Antinuke and AutoMod use this one shared list. Choose only the bypasses "
                    "the member needs."
                ),
                color=discord.Color.dark_teal(),
            )
        )

    @whitelist.command(name="add", aliases=["a", "set"])
    @security_manager()
    async def wl_add(self, ctx: commands.Context, member: discord.Member):
        await self._start_add(ctx, member)

    async def _start_add(self, ctx: commands.Context, member: discord.Member):
        if member.id in {ctx.guild.owner_id, self.bot.user.id}:
            return await ctx.send("The server owner and this bot are already protected.")
        if _bot_whitelist_blocked(ctx.guild, member, ctx.author.id):
            return await ctx.send(BOT_WL_DENIED)

        enabled = await get_whitelisted_features(ctx.guild.id, member.id)
        view = WhitelistSettingsView(self.bot, ctx.guild.id, member.id, enabled)
        hint = (
            None
            if enabled
            else "Pick features from the menu below to toggle them on or off, "
            "or press **Enable All** to whitelist everything."
        )
        await ctx.send(
            embed=_whitelist_embed(ctx.guild, member.id, enabled, self.bot, hint=hint),
            view=view,
            allowed_mentions=NO_PING,
        )

    @whitelist.command(name="settings", aliases=["config", "panel"])
    @security_manager()
    async def wl_settings(self, ctx: commands.Context, member: discord.Member):
        if _bot_whitelist_blocked(ctx.guild, member, ctx.author.id):
            return await ctx.send(BOT_WL_DENIED)
        enabled = await get_whitelisted_features(ctx.guild.id, member.id)
        view = WhitelistSettingsView(self.bot, ctx.guild.id, member.id, enabled)
        await ctx.send(
            embed=_whitelist_embed(ctx.guild, member.id, enabled, self.bot),
            view=view,
            allowed_mentions=NO_PING,
        )

    @whitelist.command(name="remove", aliases=["rm", "delete", "del"])
    @security_manager()
    async def wl_remove(self, ctx: commands.Context, member: discord.Member):
        removed = await remove_whitelisted(ctx.guild.id, member.id)
        message = (
            f"{member.mention} was removed from the shared whitelist."
            if removed
            else f"{member.mention} had no active whitelist features."
        )
        await ctx.send(
            embed=discord.Embed(title="Whitelist updated", description=message),
            allowed_mentions=NO_PING,
        )

    @whitelist.command(name="list", aliases=["show", "view", "all"])
    @security_manager()
    async def wl_list(self, ctx: commands.Context):
        ids = await get_whitelisted(ctx.guild.id)
        if not ids:
            body = "No members are whitelisted."
        else:
            lines = []
            for index, user_id in enumerate(ids[:40], start=1):
                features = await get_whitelisted_features(ctx.guild.id, user_id)
                lines.append(
                    f"`{index}.` <@{user_id}> — `{len(features)} feature(s)`"
                )
            body = "\n".join(lines)
            if len(ids) > 40:
                body += f"\n…and {len(ids) - 40} more."
        await ctx.send(
            embed=discord.Embed(
                title=f"Shared Whitelist ({len(ids)})",
                description=body,
                color=discord.Color.dark_teal(),
            ),
            allowed_mentions=NO_PING,
        )

    @whitelist.command(name="reset", aliases=["clear"])
    @security_manager()
    async def wl_reset(self, ctx: commands.Context):
        if not await confirmation_prompt(ctx, self.bot.user):
            return
        count = await clear_whitelist(ctx.guild.id)
        await ctx.send(
            embed=discord.Embed(
                title="Whitelist cleared",
                description=f"Removed {count} member(s) and their feature settings.",
            )
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(Whitelist(bot))
