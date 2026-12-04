"""Handlerlar uchun umumiy yordamchilar: faol buyurtmalar, yengil vazifa yordamchisi, xabar bo‘laklash."""
from __future__ import annotations

import asyncio
import html
import logging
from datetime import datetime
from typing import Awaitable, Callable, TypeVar

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message

from .. import billing
from .. import texts as T
from ..ai import AIBusy, AIUnsupported
from ..config import Settings
from ..db import TASHKENT, Database
from ..keyboards import bonus_hint_kb

log = logging.getLogger(__name__)
R = TypeVar("R")

ACTIVE: set[int] = set()  # hozir vazifasi bajarilayotgan foydalanuvchilar (bittadan ortiq emas)
_tasks: set[asyncio.Task] = set()  # fon vazifalarini "axlat yig‘uvchi"dan saqlash uchun
JOB_TIMEOUT_S = 300  # yengil vazifa uchun maksimal vaqt


def spawn(coro) -> asyncio.Task:
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return task


def chunks(text: str, limit: int = 3900) -> list[str]:
    """Matnni Telegram xabar chegarasiga (4096) sig‘adigan bo‘laklarga bo‘ladi."""
    parts: list[str] = []
    cur = ""
    for line in text.split("\n"):
        while len(line) > limit:
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(line[:limit])
            line = line[limit:]
        if cur and len(cur) + len(line) + 1 > limit:
            parts.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur.strip():
        parts.append(cur)
    return parts


async def send_plain(target: Message, text: str) -> None:
    """Model matnini HTML sifatida emas, oddiy matn qilib yuboradi."""
    for part in chunks(text):
        await target.answer(part, parse_mode=None)


async def safe_edit(bot: Bot, chat_id: int, message_id: int, text: str, **kw) -> None:
    try:
        await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id, **kw)
    except TelegramAPIError as e:  # "message is not modified", flood limit va h.k.
        log.debug("edit_message_text e’tiborsiz qoldirildi: %s", e)


async def safe_delete(bot: Bot, chat_id: int, message_id: int) -> None:
    try:
        await bot.delete_message(chat_id, message_id)
    except TelegramAPIError:
        pass


def fail_text(exc: BaseException) -> str:
    if isinstance(exc, AIUnsupported):
        return T.FAILED_UNSUPPORTED
    return T.FAILED_BUSY if isinstance(exc, AIBusy) else T.FAILED


def fmt_date(ts: int) -> str:
    return datetime.fromtimestamp(ts, TASHKENT).strftime("%d.%m")


async def deny_limit(target: Message, kind: str) -> None:
    heavy = billing.is_heavy(kind)
    await target.answer(
        T.LIMIT_REACHED if heavy else T.LIGHT_LIMIT_REACHED,
        reply_markup=bonus_hint_kb() if heavy else None,
    )


async def notify_referral(bot: Bot, info: dict | None) -> None:
    """Taklif qilgan do‘stga bonus berilgani haqida xabar."""
    if not info:
        return
    try:
        await bot.send_message(info["referrer"], T.REF_NEW_FRIEND.format(n=info["reward"]))
    except TelegramAPIError:
        pass


async def light_job(
    target: Message,
    bot: Bot,
    db: Database,
    settings: Settings,
    uid: int,
    kind: str,
    topic: str,
    work: Callable[[], Awaitable[R]],
    status_text: str,
    timeout: float = JOB_TIMEOUT_S,
) -> R | None:
    """Yengil vazifa: limitni band qiladi, ishni bajaradi, xatoda limitni qaytaradi.
    Muvaffaqiyatda natijani qaytaradi; rad etilsa yoki xato bo‘lsa — foydalanuvchiga xabar berib, None."""
    if uid in ACTIVE:
        await target.answer(T.BUSY)
        return None
    order_id = await billing.reserve(db, settings, uid, kind, topic)
    if order_id is None:
        await deny_limit(target, kind)
        return None

    ACTIVE.add(uid)
    status = None
    try:
        status = await target.answer(status_text)
        await db.set_order_message(order_id, status.chat.id, status.message_id)
        result = await asyncio.wait_for(work(), timeout)
    except Exception as exc:
        log.exception("Vazifa bajarilmadi (kind=%s, user=%s)", kind, uid)
        await db.fail_order(order_id, f"{type(exc).__name__}: {exc}")
        await target.answer(fail_text(exc))
        return None
    else:
        await billing.complete(db, settings, order_id)
        return result
    finally:
        ACTIVE.discard(uid)
        if status is not None:
            await safe_delete(bot, status.chat.id, status.message_id)


def esc(text: str) -> str:
    return html.escape(text, quote=False)
