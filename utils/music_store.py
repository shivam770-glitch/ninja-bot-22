"""Tiny SQLite + in-memory replacements for the Postgres (bot.db) and Redis (bot.redis)
that the Mythos music cogs expect. No external database needed."""
from __future__ import annotations

import asyncio
import re
import sqlite3
from pathlib import Path

import aiohttp
import aiosqlite

DB_PATH = Path("data/music.db")
_PARAM = re.compile(r"\$(\d+)")          # asyncpg $1  ->  sqlite ?1


def _q(sql: str) -> str:
    return _PARAM.sub(r"?\1", sql)


class SqlitePool:
    """Subset of asyncpg.Pool used by the music cogs: execute / fetch / fetchrow."""

    def __init__(self, path: Path):
        self.path = path
        self._db: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(str(self.path))
        self._db.row_factory = sqlite3.Row

    async def execute(self, sql: str, *args):
        async with self._lock:
            await self._db.execute(_q(sql), args)
            await self._db.commit()

    async def fetch(self, sql: str, *args):
        async with self._lock:
            cur = await self._db.execute(_q(sql), args)
            rows = await cur.fetchall()
            await cur.close()
            return rows

    async def fetchrow(self, sql: str, *args):
        async with self._lock:
            cur = await self._db.execute(_q(sql), args)
            row = await cur.fetchone()
            await cur.close()
            return row

    async def close(self) -> None:
        if self._db is not None:
            await self._db.close()
            self._db = None


class _Pipeline:
    def __init__(self, cache: "MemoryCache"):
        self._cache = cache
        self._ops: list[tuple[str, tuple]] = []

    def set(self, key, value, *a, **k):
        self._ops.append((key, (value,)))
        return self

    async def execute(self):
        for key, (value,) in self._ops:
            self._cache._data[key] = value
        self._ops.clear()
        return []


class MemoryCache:
    """Subset of redis.asyncio.Redis used by the music cogs (in-process only)."""

    def __init__(self):
        self._data: dict[str, str] = {}

    async def get(self, key):
        return self._data.get(key)

    async def set(self, key, value, *a, **k):
        self._data[key] = value
        return True

    async def delete(self, *keys):
        for key in keys:
            self._data.pop(key, None)

    async def ping(self):
        return True

    def pipeline(self):
        return _Pipeline(self)

    async def aclose(self):
        self._data.clear()


async def init_music_services(bot) -> None:
    """Attach bot.db / bot.redis / bot.session for the music cogs (safe to call twice)."""
    if getattr(bot, "db", None) is None:
        pool = SqlitePool(DB_PATH)
        await pool.connect()
        bot.db = pool
    if getattr(bot, "redis", None) is None:
        bot.redis = MemoryCache()
    if getattr(bot, "session", None) is None:
        bot.session = aiohttp.ClientSession()


async def close_music_services(bot) -> None:
    session = getattr(bot, "session", None)
    if session is not None and not session.closed:
        await session.close()
    db = getattr(bot, "db", None)
    if db is not None:
        await db.close()
