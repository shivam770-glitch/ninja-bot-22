"""Mythos had a blacklist / ignore-channel system (Nexus). Supra does not use it, so
this check always passes. Keep the decorator so the music cogs stay unchanged."""
from discord.ext import commands


def bl_ignore_check():
    async def predicate(ctx: commands.Context) -> bool:
        return True
    return commands.check(predicate)
