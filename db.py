from __future__ import annotations

import asyncio
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

TASHKENT = timezone(timedelta(hours=5))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY,
    username    TEXT,
    full_name   TEXT,
    created_at  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    kind        TEXT NOT NULL,
    topic       TEXT NOT NULL,
    status      TEXT NOT NULL,            -- running | done | failed
    error       TEXT,
    created_at  INTEGER NOT NULL,
    finished_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_orders_user_time ON orders(user_id, created_at);
"""


def _today_start_ts() -> int:
    now = datetime.now(TASHKENT)
    return int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


class Database:
    """Kichik SQLite qatlami. Bloklovchi chaqiruvlar thread ichida bajariladi."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SCHEMA)
        self._lock = asyncio.Lock()

    async def _run(self, fn):
        async with self._lock:
            return await asyncio.to_thread(fn)

    async def upsert_user(self, user_id: int, username: str | None, full_name: str) -> None:
        def op():
            self._conn.execute(
                "INSERT INTO users(id, username, full_name, created_at) VALUES(?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET username=excluded.username, full_name=excluded.full_name",
                (user_id, username, full_name, int(time.time())),
            )
            self._conn.commit()

        await self._run(op)

    async def count_today(self, user_id: int) -> int:
        """Bugungi (Toshkent vaqti) muvaffaqiyatli yoki jarayondagi buyurtmalar soni."""

        def op():
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM orders WHERE user_id=? AND created_at>=? AND status IN ('running','done')",
                (user_id, _today_start_ts()),
            ).fetchone()
            return int(row["c"])

        return await self._run(op)

    async def create_order(self, user_id: int, kind: str, topic: str) -> int:
        def op():
            cur = self._conn.execute(
                "INSERT INTO orders(user_id, kind, topic, status, created_at) VALUES(?,?,?,?,?)",
                (user_id, kind, topic[:300], "running", int(time.time())),
            )
            self._conn.commit()
            return int(cur.lastrowid)

        return await self._run(op)

    async def finish_order(self, order_id: int, status: str, error: str | None = None) -> None:
        def op():
            self._conn.execute(
                "UPDATE orders SET status=?, error=?, finished_at=? WHERE id=?",
                (status, error, int(time.time()), order_id),
            )
            self._conn.commit()

        await self._run(op)

    async def stats(self) -> dict:
        def op():
            users = self._conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
            day_ago = int(time.time()) - 86400
            by_kind = self._conn.execute(
                "SELECT kind, COUNT(*) AS c FROM orders WHERE status='done' GROUP BY kind"
            ).fetchall()
            last24 = self._conn.execute(
                "SELECT COUNT(*) AS c FROM orders WHERE created_at>=?", (day_ago,)
            ).fetchone()["c"]
            failed = self._conn.execute(
                "SELECT COUNT(*) AS c FROM orders WHERE status='failed' AND created_at>=?", (day_ago,)
            ).fetchone()["c"]
            return {
                "users": users,
                "by_kind": {r["kind"]: r["c"] for r in by_kind},
                "last24": last24,
                "failed24": failed,
            }

        return await self._run(op)
