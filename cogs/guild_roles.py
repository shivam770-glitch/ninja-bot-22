"""Supra branded roles - when Supra joins a server it creates its own roles and keeps them on itself.

* Roles are cosmetic (no permissions); the bot's real permissions come from its invite.
* Roles are created without Administrator and sit just under the bot's top role.
* `setuproles` (Manage Server) recreates any missing role; `removeroles` deletes them.
"""
import discord
from discord.ext import commands

from utils.config import OWNER_IDS

BRAND_ROLES = [
    ("Supra Prime Security™", discord.Colour(0xFFFFFF)),
    ("Supra Anti-Nuke Guard™", discord.Colour(0xED4245)),
    ("Supra Server Guardian™", discord.Colour(0x9B59B6)),
]


class GuildRoles(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def _ensure(self, guild: discord.Guild) -> tuple[list[str], str | None]:
        me = guild.me
        if not me.guild_permissions.manage_roles:
            return [], "I need the `Manage Roles` permission."
        created = []
        for name, colour in BRAND_ROLES:
            role = discord.utils.get(guild.roles, name=name)
            try:
                if role is None:
                    role = await guild.create_role(
                        name=name, colour=colour, permissions=discord.Permissions.none(),
                        reason="Supra branded role",
                    )
                    created.append(name)
                if role not in me.roles and role < me.top_role:
                    await me.add_roles(role, reason="Supra branded role")
            except discord.NotFound:
                return created, None          # server no longer reachable - nothing to do
            except discord.Forbidden:
                return created, (f"`{name}`: missing permission - give the bot **Manage Roles** "
                                 "and drag the bot's role above the other roles.")
            except discord.HTTPException as e:
                return created, f"`{name}`: {str(e)[:120]}"
        # lift the roles right under the bot's top role (best effort)
        try:
            top = me.top_role.position
            roles = [discord.utils.get(guild.roles, name=n) for n, _ in BRAND_ROLES]
            positions = {r: max(1, top - 1 - i) for i, r in enumerate(roles) if r and r < me.top_role}
            if positions:
                await guild.edit_role_positions(positions=positions)
        except discord.HTTPException:
            pass
        return created, None

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild):
        created, err = await self._ensure(guild)
        if err:
            print(f"[roles] {guild.id}: {err}")

    @commands.command(name="setuproles")
    @commands.guild_only()
    async def setuproles(self, ctx):
        """Create Supra's branded roles and assign them to the bot."""
        if not (ctx.author.id in OWNER_IDS or ctx.author.guild_permissions.manage_guild):
            return await ctx.send("You need the `Manage Server` permission.")
        created, err = await self._ensure(ctx.guild)
        if err:
            return await ctx.send(f"Role setup incomplete: {err}")
        await ctx.send("Roles ready: " + (", ".join(f"**{n}**" for n in created) if created else "all roles already exist."))

    @commands.command(name="removeroles")
    @commands.guild_only()
    async def removeroles(self, ctx):
        """Delete Supra's branded roles."""
        if not (ctx.author.id in OWNER_IDS or ctx.author.guild_permissions.manage_guild):
            return await ctx.send("You need the `Manage Server` permission.")
        n = 0
        for name, _ in BRAND_ROLES:
            r = discord.utils.get(ctx.guild.roles, name=name)
            if r and r < ctx.guild.me.top_role:
                try:
                    await r.delete(reason="Supra removeroles")
                    n += 1
                except discord.HTTPException:
                    pass
        await ctx.send(f"Removed {n} role(s).")


async def setup(bot):
    await bot.add_cog(GuildRoles(bot))
