"""Bot to‘xtaganda/qayta ishga tushganda chala qolgan buyurtmalarni tiklash.

Northflank kabi joylarda har deploy jarayonni o‘chiradi: fondagi vazifa o‘ladi, «tayyorlanmoqda…» xabari
abadiy qolib ketadi va buyurtma kunlik limitni band qilib turadi. Bu modul shuni tozalaydi."""
from __future__ import annotations

import asyncio
import html
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from . import texts as T
from .db import Database

log = logging.getLogger(__name__)
NOTIFY_DELAY_S = 0.05


def _what(row: dict) -> str:
    topic = (row.get("topic") or "").strip().replace("\n", " ")
    if len(topic) > 60:
        topic = topic[:57] + "…"
    return html.escape(f"«{topic}»" if topic else "so‘nggi so‘rovingiz", quote=False)


async def recover_orphans(bot: Bot, db: Database, reason: str) -> int:
    """Hamma «running» buyurtmalarni yopadi va egalariga xabar beradi. Qaytaradi: nechta topildi."""
    rows = await db.recover_running(reason)
    for row in rows:
        if row.get("chat_id") and row.get("msg_id"):
            try:  # «Reja tuzilmoqda…» kabi xabar osilib qolmasin
                await bot.edit_message_text(T.STOPPED_MARK, chat_id=row["chat_id"], message_id=row["msg_id"])
            except TelegramAPIError:
                pass
        try:
            await bot.send_message(row.get("chat_id") or row["user_id"], T.FAILED_RESTART.format(what=_what(row)))
        except TelegramAPIError as exc:
            log.info("Chala buyurtma egasiga xabar yuborilmadi (order=%s): %s", row["id"], exc)
        await asyncio.sleep(NOTIFY_DELAY_S)
    if rows:
        log.warning("Chala qolgan %d ta buyurtma yopildi (%s)", len(rows), reason)
    return len(rows)
