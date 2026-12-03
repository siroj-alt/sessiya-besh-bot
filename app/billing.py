"""Limitlar va bonuslar: sozlamalar bazadan (admin o‘zgartira oladi), bo‘lmasa .env dagi qiymat."""
from __future__ import annotations

from dataclasses import dataclass

from .config import Settings
from .db import HEAVY_KINDS, Database

LIMIT_KEYS = {
    "daily_limit": "Kunlik asosiy limit (referat, mustaqil ish, taqdimot, yozma ish)",
    "light_limit": "Kunlik yengil limit (test, savol, quiz, tarjima, konspekt…)",
    "ref_reward": "Do‘st taklif qilgani uchun bonus (do‘st birinchi ishini bajargach)",
    "ref_welcome": "Taklif orqali kelgan do‘stga boshlang‘ich bonus",
}


@dataclass(frozen=True)
class Limits:
    daily_limit: int
    light_limit: int
    ref_reward: int
    ref_welcome: int


async def get_limits(db: Database, settings: Settings) -> Limits:
    async def one(key: str, default: int) -> int:
        raw = await db.get_setting(key)
        try:
            return max(0, int(raw)) if raw is not None else default
        except ValueError:
            return default

    return Limits(
        daily_limit=await one("daily_limit", settings.daily_limit),
        light_limit=await one("light_limit", settings.light_limit),
        ref_reward=await one("ref_reward", settings.ref_reward),
        ref_welcome=await one("ref_welcome", settings.ref_welcome),
    )


def is_admin(settings: Settings, user_id: int) -> bool:
    return user_id in settings.admin_ids


def is_heavy(kind: str) -> bool:
    return kind in HEAVY_KINDS


async def can_order(db: Database, settings: Settings, user_id: int, kind: str) -> bool:
    """Boshlashdan oldin tezkor tekshiruv (haqiqiy band qilish `reserve` da)."""
    if is_admin(settings, user_id):
        return True
    lim = await get_limits(db, settings)
    q = await db.quota(user_id, lim.daily_limit, lim.light_limit)
    if is_heavy(kind):
        return q["daily_left"] > 0 or q["bonus"] > 0
    return q["light_left"] > 0


async def reserve(db: Database, settings: Settings, user_id: int, kind: str, topic: str) -> int | None:
    lim = await get_limits(db, settings)
    return await db.reserve_order(
        user_id, kind, topic, lim.daily_limit, lim.light_limit, unlimited=is_admin(settings, user_id)
    )


async def complete(db: Database, settings: Settings, order_id: int, payload: dict | None = None) -> dict | None:
    """Buyurtmani muvaffaqiyatli tugatadi. Referal bonusi berilgan bo‘lsa, uning ma’lumotini qaytaradi."""
    lim = await get_limits(db, settings)
    return await db.complete_order(order_id, payload, ref_reward=lim.ref_reward)


async def left_text(db: Database, settings: Settings, user_id: int) -> str:
    """Foydalanuvchiga ko‘rsatiladigan qisqa holat matni."""
    if is_admin(settings, user_id):
        return "Administrator — limitlar qo‘llanmaydi."
    lim = await get_limits(db, settings)
    q = await db.quota(user_id, lim.daily_limit, lim.light_limit)
    return (
        f"Asosiy buyurtmalar: {q['daily_left']}/{lim.daily_limit} qoldi\n"
        f"Bonus buyurtmalar: {q['bonus']}\n"
        f"Yengil amallar: {q['light_left']}/{lim.light_limit} qoldi"
    )
