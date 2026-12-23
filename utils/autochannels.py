"""Per-server channel settings for the auto-setup features (goodbye / invite log)."""
from __future__ import annotations

from pathlib import Path

import aiosqlite

DB_DIR = Path("db")
DB_PATH = DB_DIR / "autochannels.db"


async def _connect() -> aiosqlite.Connection:
    DB_DIR.mkdir(exist_ok=True)
    db = await aiosqlite.connect(str(DB_PATH))
    await db.execute(
        "CREATE TABLE IF NOT EXISTS auto_channels ("
        "guild_id INTEGER NOT NULL, kind TEXT NOT NULL, channel_id INTEGER NOT NULL, "
        "PRIMARY KEY (guild_id, kind))"
    )
    return db


async def set_channel(guild_id: int, kind: str, channel_id: int) -> None:
    db = await _connect()
    try:
        await db.execute(
            "INSERT INTO auto_channels (guild_id, kind, channel_id) VALUES (?,?,?) "
            "ON CONFLICT(guild_id, kind) DO UPDATE SET channel_id = excluded.channel_id",
            (guild_id, kind, channel_id),
        )
        await db.commit()
    finally:
        await db.close()


async def get_channel(guild_id: int, kind: str) -> int | None:
    db = await _connect()
    try:
        async with db.execute(
            "SELECT channel_id FROM auto_channels WHERE guild_id=? AND kind=?", (guild_id, kind)
        ) as cur:
            row = await cur.fetchone()
        return row[0] if row else None
    finally:
        await db.close()


async def clear_channel(guild_id: int, kind: str) -> bool:
    db = await _connect()
    try:
        cur = await db.execute("DELETE FROM auto_channels WHERE guild_id=? AND kind=?", (guild_id, kind))
        await db.commit()
        return cur.rowcount > 0
    finally:
        await db.close()
