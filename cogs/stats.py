import discord
from discord.ext import commands
import psutil
import platform
import time

from utils.ui import stats_paged_container, info_container, denied_container
from utils import emojis as E


class Stats(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    def _uptime(self) -> str:
        s = int(time.time() - self.bot.start_time)
        d, s = divmod(s, 86400)
        h, s = divmod(s, 3600)
        m, s = divmod(s, 60)
        return f"{d}d {h}h {m}m {s}s"

    @staticmethod
    def _fmt(n: int) -> str:
        if n >= 1_000_000:
            return f"{n/1_000_000:.1f}M"
        if n >= 1_000:
            return f"{n/1_000:.1f}K"
        return str(n)

    def _build_bot_info(self, ctx) -> str:
        total_users    = sum(g.member_count for g in self.bot.guilds)
        total_guilds   = len(self.bot.guilds)
        total_channels = sum(len(g.channels) for g in self.bot.guilds)
        uptime         = self._uptime()
        ws_ms          = round(self.bot.latency * 1000)

        proc      = psutil.Process()
        mem_mb    = proc.memory_info().rss / 1024 / 1024
        cpu_pct   = psutil.cpu_percent(interval=0.1)
        py_ver    = platform.python_version()
        dpy_ver   = discord.__version__
        shards    = getattr(self.bot, "shard_count", None) or 1
        cur_shard = getattr(ctx.guild, "shard_id", 0) if ctx.guild else 0
        total_cmd = len(list(self.bot.walk_commands()))
        os_str    = f"{platform.system()} {platform.release()}"

        body = (
            f"### {E.INFO}  General\n"
            f"> {E.INFO} **Servers :** `{self._fmt(total_guilds)}`\n"
            f"> {E.INFO} **Users :** `{self._fmt(total_users)}`\n"
            f"> {E.INFO} **Channels :** `{self._fmt(total_channels)}`\n"
            f"> {E.INFO} **Commands :** `{total_cmd}`\n"
            f"\n"
            f"### {E.SYSTEM}  System\n"
            f"> {E.CPU} **CPU :** `{cpu_pct}%`\n"
            f"> {E.MEMORY} **RAM :** `{mem_mb:.1f} MB`\n"
            f"> {E.INFO} **OS :** `{os_str}`\n"
            f"> {E.INFO} **Python :** `{py_ver}`\n"
            f"> {E.INFO} **discord.py :** `{dpy_ver}`\n"
            f"\n"
            f"### {E.UPTIME}  Runtime\n"
            f"> {E.PING} **Latency :** `{ws_ms} ms`\n"
            f"> {E.SHARD_OK} **Shard :** `{cur_shard}/{shards}`\n"
            f"> {E.UPTIME} **Uptime :** `{uptime}`"
        )
        return body

    @commands.command(name="stats", aliases=["botstats", "botinfo", "bi"])
    async def stats(self, ctx):
        await ctx.typing()

        bot_info_body = self._build_bot_info(ctx)

        view = stats_paged_container(
            author_id     = ctx.author.id,
            bot_name      = self.bot.BOT_NAME,
            bot_avatar    = self.bot.user.display_avatar.url,
            invite_url    = getattr(self.bot, "INVITE_URL", self.bot.SUPPORT_SERVER),
            support_url   = self.bot.SUPPORT_SERVER,
            bot_info_body = bot_info_body,
        )
        await ctx.send(view=view)

    @commands.command(name="uptime", aliases=["up"])
    async def uptime(self, ctx):
        kwargs = info_container(
            f"Uptime {E.UPTIME}",
            f"`{self._uptime()}`",
        )
        await ctx.send(**kwargs)

    @commands.command(name="system", aliases=["sys"])
    async def system(self, ctx):
        proc    = psutil.Process()
        mem_mb  = proc.memory_info().rss / 1024 / 1024
        cpu_pct = psutil.cpu_percent(interval=0.5)

        body = (
            f"{E.CPU} **CPU :** `{cpu_pct}%`\n"
            f"{E.MEMORY} **RAM :** `{mem_mb:.1f} MB`\n"
            f"{E.INFO} **OS :** `{platform.system()} {platform.release()}`\n"
            f"{E.INFO} **Python :** `{platform.python_version()}`\n"
            f"{E.INFO} **discord.py :** `{discord.__version__}`"
        )
        kwargs = info_container(f"{E.SYSTEM} System Info", body)
        await ctx.send(**kwargs)


async def setup(bot):
    await bot.add_cog(Stats(bot))
