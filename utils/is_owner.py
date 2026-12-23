from discord.ext import commands

from utils.config import OWNER_IDS   # shared with the rest of Supra


class SilentNotOwner(commands.CheckFailure):
    """Raised after the cog already sent its own message; main.py swallows it silently."""


def is_owner():
    async def predicate(ctx: commands.Context) -> bool:
        if ctx.author.id not in OWNER_IDS:
            raise SilentNotOwner()
        return True
    return commands.check(predicate)
