from __future__ import annotations

import asyncio
import json
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

TASHKENT = timezone(timedelta(hours=5))

# Kunlik "asosiy" limitga kiradigan (og‘ir) buyurtmalar. Qolganlari — yengil (alohida limit).
HEAVY_KINDS = ("referat", "mustaqil", "taqdimot", "yozma")
KEEP_PAYLOADS = 20  # har bir foydalanuvchida oxirgi nechta ish saqlanadi ("Mening ishlarim")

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
CREATE TABLE IF NOT EXISTS channels (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id     INTEGER NOT NULL UNIQUE,
    title       TEXT NOT NULL,
    username    TEXT,
    invite_link TEXT,
    mandatory   INTEGER NOT NULL DEFAULT 1,   -- 1: obuna bo‘lmasa bot ishlamaydi
    reward      INTEGER NOT NULL DEFAULT 0,   -- obuna uchun beriladigan bonus buyurtmalar
    active      INTEGER NOT NULL DEFAULT 1,
    created_at  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS channel_bonus (
    user_id     INTEGER NOT NULL,
    channel_id  INTEGER NOT NULL,
    created_at  INTEGER NOT NULL,
    PRIMARY KEY (user_id, channel_id)
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

# Eski bazalar uchun: yangi ustunlar (CREATE TABLE IF NOT EXISTS ularni qo‘shmaydi)
NEW_COLUMNS = {
    "users": {
        "bonus": "INTEGER NOT NULL DEFAULT 0",
        "ref_by": "INTEGER",
        "ref_rewarded": "INTEGER NOT NULL DEFAULT 0",
    },
    "orders": {
        "used_bonus": "INTEGER NOT NULL DEFAULT 0",
        "payload": "TEXT",
        "chat_id": "INTEGER",  # «tayyorlanmoqda…» xabari qayerda — bot qayta ishga tushsa xabar berish uchun
        "msg_id": "INTEGER",
    },
}


def _today_start_ts() -> int:
    now = datetime.now(TASHKENT)
    return int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


def _heavy_sql() -> str:
    return ",".join(f"'{k}'" for k in HEAVY_KINDS)


class Database:
    """Kichik SQLite qatlami. Bloklovchi chaqiruvlar thread ichida, bitta qulf ostida bajariladi
    (shuning uchun "tekshir va yoz" amallari bo‘linmaydi)."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SCHEMA)
        for table, cols in NEW_COLUMNS.items():
            have = {r["name"] for r in self._conn.execute(f"PRAGMA table_info({table})")}
            for col, ddl in cols.items():
                if col not in have:
                    self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
        self._conn.commit()
        self._lock = asyncio.Lock()

    async def _run(self, fn):
        async with self._lock:
            return await asyncio.to_thread(fn)

    # ------------------------------------------------------------ foydalanuvchilar

    async def upsert_user(
        self,
        user_id: int,
        username: str | None,
        full_name: str,
        ref_by: int | None = None,
        welcome_bonus: int = 0,
    ) -> bool:
        """Foydalanuvchini yozadi. Yangi bo‘lsa True qaytaradi (referal faqat yangi foydalanuvchiga qo‘llanadi)."""

        def op():
            exists = self._conn.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone()
            if exists:
                self._conn.execute(
                    "UPDATE users SET username=?, full_name=? WHERE id=?", (username, full_name, user_id)
                )
                self._conn.commit()
                return False
            referrer = None
            if ref_by and ref_by != user_id:
                row = self._conn.execute("SELECT id FROM users WHERE id=?", (ref_by,)).fetchone()
                referrer = row["id"] if row else None
            self._conn.execute(
                "INSERT INTO users(id, username, full_name, created_at, ref_by, bonus) VALUES(?,?,?,?,?,?)",
                (user_id, username, full_name, int(time.time()), referrer, welcome_bonus if referrer else 0),
            )
            self._conn.commit()
            return True

        return await self._run(op)

    async def get_user(self, user_id: int) -> dict | None:
        def op():
            row = self._conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
            return dict(row) if row else None

        return await self._run(op)

    async def add_bonus(self, user_id: int, n: int) -> bool:
        def op():
            cur = self._conn.execute("UPDATE users SET bonus=MAX(0, bonus+?) WHERE id=?", (n, user_id))
            self._conn.commit()
            return cur.rowcount > 0

        return await self._run(op)

    async def all_user_ids(self) -> list[int]:
        return await self._run(lambda: [r["id"] for r in self._conn.execute("SELECT id FROM users ORDER BY id")])

    async def referral_count(self, user_id: int) -> int:
        """Taklif qilgan va birinchi buyurtmasini bajargan do‘stlar soni."""

        def op():
            return int(
                self._conn.execute(
                    "SELECT COUNT(*) AS c FROM users WHERE ref_by=? AND ref_rewarded=1", (user_id,)
                ).fetchone()["c"]
            )

        return await self._run(op)

    # ------------------------------------------------------------ sozlamalar

    async def get_setting(self, key: str, default: str | None = None) -> str | None:
        def op():
            row = self._conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            return row["value"] if row else default

        return await self._run(op)

    async def set_setting(self, key: str, value: str) -> None:
        def op():
            self._conn.execute(
                "INSERT INTO settings(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )
            self._conn.commit()

        await self._run(op)

    # ------------------------------------------------------------ buyurtmalar va limit

    def _used_today(self, user_id: int, heavy: bool) -> int:
        if heavy:
            sql = (
                f"SELECT COUNT(*) AS c FROM orders WHERE user_id=? AND created_at>=? AND used_bonus=0 "
                f"AND status IN ('running','done') AND kind IN ({_heavy_sql()})"
            )
        else:
            sql = (
                f"SELECT COUNT(*) AS c FROM orders WHERE user_id=? AND created_at>=? "
                f"AND status IN ('running','done') AND kind NOT IN ({_heavy_sql()})"
            )
        return int(self._conn.execute(sql, (user_id, _today_start_ts())).fetchone()["c"])

    async def quota(self, user_id: int, daily_limit: int, light_limit: int) -> dict:
        """Foydalanuvchining bugungi holati: qolgan asosiy, bonus va yengil buyurtmalar."""

        def op():
            row = self._conn.execute("SELECT bonus FROM users WHERE id=?", (user_id,)).fetchone()
            bonus = int(row["bonus"]) if row else 0
            heavy_used = self._used_today(user_id, True)
            light_used = self._used_today(user_id, False)
            return {
                "daily_left": max(0, daily_limit - heavy_used),
                "bonus": bonus,
                "light_left": max(0, light_limit - light_used),
                "heavy_used": heavy_used,
                "light_used": light_used,
            }

        return await self._run(op)

    async def reserve_order(
        self,
        user_id: int,
        kind: str,
        topic: str,
        daily_limit: int,
        light_limit: int,
        unlimited: bool = False,
    ) -> int | None:
        """Limitni tekshiradi va buyurtmani BIR AMALDA yaratadi. Limit tugagan bo‘lsa None.
        Asosiy limit tugasa, bonus buyurtma sarflanadi (xato bo‘lsa — qaytariladi)."""
        heavy = kind in HEAVY_KINDS

        def op():
            used_bonus = 0
            if not unlimited:
                if heavy:
                    if self._used_today(user_id, True) >= daily_limit:
                        row = self._conn.execute("SELECT bonus FROM users WHERE id=?", (user_id,)).fetchone()
                        if not row or row["bonus"] <= 0:
                            return None
                        self._conn.execute("UPDATE users SET bonus=bonus-1 WHERE id=?", (user_id,))
                        used_bonus = 1
                elif self._used_today(user_id, False) >= light_limit:
                    return None
            cur = self._conn.execute(
                "INSERT INTO orders(user_id, kind, topic, status, created_at, used_bonus) VALUES(?,?,?,?,?,?)",
                (user_id, kind, topic[:300], "running", int(time.time()), used_bonus),
            )
            self._conn.commit()
            return int(cur.lastrowid)

        return await self._run(op)

    async def complete_order(self, order_id: int, payload: dict | None = None, ref_reward: int = 0) -> dict | None:
        """Buyurtmani tugatadi. Birinchi muvaffaqiyatli og‘ir buyurtmada taklif qilgan do‘stga bonus beradi.
        Referal yutuq berilsa {"referrer", "reward", "invitee"} qaytaradi."""

        def op():
            row = self._conn.execute("SELECT user_id, kind FROM orders WHERE id=?", (order_id,)).fetchone()
            if not row:
                return None
            self._conn.execute(
                "UPDATE orders SET status='done', finished_at=?, payload=COALESCE(?, payload) WHERE id=?",
                (int(time.time()), json.dumps(payload, ensure_ascii=False) if payload is not None else None, order_id),
            )
            result = None
            if row["kind"] in HEAVY_KINDS and ref_reward > 0:
                u = self._conn.execute(
                    "SELECT ref_by, ref_rewarded FROM users WHERE id=?", (row["user_id"],)
                ).fetchone()
                if u and u["ref_by"] and not u["ref_rewarded"]:
                    self._conn.execute("UPDATE users SET ref_rewarded=1 WHERE id=?", (row["user_id"],))
                    cur = self._conn.execute("UPDATE users SET bonus=bonus+? WHERE id=?", (ref_reward, u["ref_by"]))
                    if cur.rowcount:
                        result = {"referrer": u["ref_by"], "reward": ref_reward, "invitee": row["user_id"]}
            if payload is not None:  # eski ishlarning og‘ir ma’lumotini tozalaymiz
                self._conn.execute(
                    "UPDATE orders SET payload=NULL WHERE user_id=? AND payload IS NOT NULL AND id NOT IN "
                    "(SELECT id FROM orders WHERE user_id=? AND payload IS NOT NULL ORDER BY id DESC LIMIT ?)",
                    (row["user_id"], row["user_id"], KEEP_PAYLOADS),
                )
            self._conn.commit()
            return result

        return await self._run(op)

    async def fail_order(self, order_id: int, error: str | None = None) -> None:
        """Buyurtma bajarilmadi: limit sarflanmaydi, bonus bo‘lsa qaytariladi."""

        def op():
            row = self._conn.execute("SELECT user_id, used_bonus, status FROM orders WHERE id=?", (order_id,)).fetchone()
            if not row or row["status"] == "failed":
                return
            self._conn.execute(
                "UPDATE orders SET status='failed', error=?, finished_at=? WHERE id=?",
                ((error or "")[:300], int(time.time()), order_id),
            )
            if row["used_bonus"]:
                self._conn.execute("UPDATE users SET bonus=bonus+1 WHERE id=?", (row["user_id"],))
            self._conn.commit()

        await self._run(op)

    async def counts(self) -> dict[str, int]:
        def op():
            c = self._conn
            return {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("users", "channels", "orders")}

        return await self._run(op)

    async def set_order_message(self, order_id: int, chat_id: int, msg_id: int) -> None:
        def op():
            self._conn.execute("UPDATE orders SET chat_id=?, msg_id=? WHERE id=?", (chat_id, msg_id, order_id))
            self._conn.commit()

        await self._run(op)

    async def recover_running(self, reason: str) -> list[dict]:
        """Jarayon to‘xtagani (deploy/qayta ishga tushish) sababli chala qolgan buyurtmalarni «failed» qiladi:
        kunlik limit band bo‘lib qolmaydi, ishlatilgan bonus qaytariladi. Qaytaradi: xabar berish uchun ro‘yxat."""

        def op():
            rows = self._conn.execute(
                "SELECT id, user_id, kind, topic, used_bonus, chat_id, msg_id FROM orders WHERE status='running'"
            ).fetchall()
            now = int(time.time())
            for r in rows:
                self._conn.execute(
                    "UPDATE orders SET status='failed', error=?, finished_at=? WHERE id=? AND status='running'",
                    (reason[:300], now, r["id"]),
                )
                if r["used_bonus"]:
                    self._conn.execute("UPDATE users SET bonus=bonus+1 WHERE id=?", (r["user_id"],))
            self._conn.commit()
            return [dict(r) for r in rows]

        return await self._run(op)

    async def get_order(self, order_id: int) -> dict | None:
        def op():
            row = self._conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["payload"] = json.loads(d["payload"]) if d.get("payload") else None
            return d

        return await self._run(op)

    async def update_payload(self, order_id: int, payload: dict) -> None:
        def op():
            self._conn.execute(
                "UPDATE orders SET payload=? WHERE id=?", (json.dumps(payload, ensure_ascii=False), order_id)
            )
            self._conn.commit()

        await self._run(op)

    async def list_works(self, user_id: int, limit: int = 8) -> list[dict]:
        def op():
            rows = self._conn.execute(
                "SELECT id, kind, topic, created_at FROM orders WHERE user_id=? AND status='done' "
                "AND payload IS NOT NULL ORDER BY id DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]

        return await self._run(op)

    # ------------------------------------------------------------ kanallar

    async def add_channel(
        self,
        chat_id: int,
        title: str,
        username: str | None,
        invite_link: str | None,
        mandatory: bool = True,
        reward: int = 0,
    ) -> int:
        """Kanalni qo‘shadi (allaqachon bo‘lsa — ma’lumotlarini yangilaydi). Qaytaradi: kanal ID."""

        def op():
            self._conn.execute(
                "INSERT INTO channels(chat_id, title, username, invite_link, mandatory, reward, created_at) "
                "VALUES(?,?,?,?,?,?,?) ON CONFLICT(chat_id) DO UPDATE SET title=excluded.title, "
                "username=excluded.username, invite_link=COALESCE(excluded.invite_link, channels.invite_link), "
                "active=1",
                (chat_id, title, username, invite_link, int(mandatory), reward, int(time.time())),
            )
            self._conn.commit()
            return int(self._conn.execute("SELECT id FROM channels WHERE chat_id=?", (chat_id,)).fetchone()["id"])

        return await self._run(op)

    async def list_channels(self, only_active: bool = False) -> list[dict]:
        def op():
            sql = "SELECT * FROM channels" + (" WHERE active=1" if only_active else "") + " ORDER BY id"
            return [dict(r) for r in self._conn.execute(sql).fetchall()]

        return await self._run(op)

    async def get_channel(self, channel_id: int) -> dict | None:
        def op():
            row = self._conn.execute("SELECT * FROM channels WHERE id=?", (channel_id,)).fetchone()
            return dict(row) if row else None

        return await self._run(op)

    async def update_channel(self, channel_id: int, **fields) -> None:
        allowed = {"mandatory", "reward", "active", "invite_link", "title", "username"}
        fields = {k: v for k, v in fields.items() if k in allowed}
        if not fields:
            return

        def op():
            sets = ", ".join(f"{k}=?" for k in fields)
            self._conn.execute(f"UPDATE channels SET {sets} WHERE id=?", (*fields.values(), channel_id))
            self._conn.commit()

        await self._run(op)

    async def delete_channel(self, channel_id: int) -> None:
        def op():
            self._conn.execute("DELETE FROM channels WHERE id=?", (channel_id,))
            self._conn.execute("DELETE FROM channel_bonus WHERE channel_id=?", (channel_id,))
            self._conn.commit()

        await self._run(op)

    async def claimed_channels(self, user_id: int) -> set[int]:
        def op():
            rows = self._conn.execute("SELECT channel_id FROM channel_bonus WHERE user_id=?", (user_id,)).fetchall()
            return {r["channel_id"] for r in rows}

        return await self._run(op)

    async def claim_channel_bonus(self, user_id: int, channel_id: int, reward: int) -> bool:
        """Obuna bonusini bir marta beradi. Allaqachon olingan bo‘lsa False."""

        def op():
            try:
                self._conn.execute(
                    "INSERT INTO channel_bonus(user_id, channel_id, created_at) VALUES(?,?,?)",
                    (user_id, channel_id, int(time.time())),
                )
            except sqlite3.IntegrityError:
                return False
            self._conn.execute("UPDATE users SET bonus=bonus+? WHERE id=?", (reward, user_id))
            self._conn.commit()
            return True

        return await self._run(op)

    # ------------------------------------------------------------ statistika

    async def stats(self) -> dict:
        def op():
            c = self._conn
            now = int(time.time())
            day_ago = now - 86400
            users = c.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
            new_today = c.execute(
                "SELECT COUNT(*) AS c FROM users WHERE created_at>=?", (_today_start_ts(),)
            ).fetchone()["c"]
            active24 = c.execute(
                "SELECT COUNT(DISTINCT user_id) AS c FROM orders WHERE created_at>=?", (day_ago,)
            ).fetchone()["c"]
            by_kind = c.execute("SELECT kind, COUNT(*) AS c FROM orders WHERE status='done' GROUP BY kind").fetchall()
            last24 = c.execute("SELECT COUNT(*) AS c FROM orders WHERE created_at>=?", (day_ago,)).fetchone()["c"]
            failed = c.execute(
                "SELECT COUNT(*) AS c FROM orders WHERE status='failed' AND created_at>=?", (day_ago,)
            ).fetchone()["c"]
            invited = c.execute("SELECT COUNT(*) AS c FROM users WHERE ref_by IS NOT NULL").fetchone()["c"]
            return {
                "users": users,
                "new_today": new_today,
                "active24": active24,
                "by_kind": {r["kind"]: r["c"] for r in by_kind},
                "last24": last24,
                "failed24": failed,
                "invited": invited,
            }

        return await self._run(op)
