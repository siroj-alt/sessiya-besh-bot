"""Tayyor ishdan keyingi amallar: tahrirlash (qisqaroq/batafsilroq/soddaroq), taqdimot dizayni,
himoya savollari va "Mening ishlarim"."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, FSInputFile, Message

from .. import texts as T
from ..ai import AIClient
from ..config import Settings
from ..db import Database
from ..generators.presentation import THEMES
from ..generators.serialize import from_dict
from ..generators.study import EDIT_MODES, make_defense
from ..keyboards import result_kb, works_kb
from ..pipeline import edit_order, render_order
from .common import ACTIVE, fmt_date, light_job, send_plain

log = logging.getLogger(__name__)
router = Router()

EDIT_TIMEOUT_S = 600


def outline_of(kind: str, content: dict) -> str:
    """Himoya savollari uchun ishning tuzilmasi (sarlavhalar)."""
    obj = from_dict(kind, content)
    if kind in ("referat", "mustaqil"):
        return "\n".join(f"{i}. {c.heading}" for i, c in enumerate(obj.chapters, 1))
    if kind == "yozma":
        return "\n".join(f"{i}. {s.heading}" for i, s in enumerate(obj.sections, 1))
    return "\n".join(f"{i}. {s.title}" for i, s in enumerate(obj.slides, 1))


async def _load_own(cb: CallbackQuery, db: Database, order_id: int) -> dict | None:
    """Buyurtmani topadi va egasini tekshiradi; muammo bo‘lsa foydalanuvchiga ogohlantirish ko‘rsatadi."""
    order = await db.get_order(order_id)
    if not order or order["status"] != "done" or not order.get("payload"):
        await cb.answer(T.ORDER_GONE, show_alert=True)
        return None
    if order["user_id"] != cb.from_user.id:
        await cb.answer(T.NOT_YOURS, show_alert=True)
        return None
    return order


def _payload_parts(order: dict) -> tuple[dict, dict]:
    p = order["payload"]
    return p["data"], p["content"]


async def send_built(bot: Bot, chat_id: int, path: Path, filename: str, caption: str, kind: str, order_id: int) -> None:
    try:
        await bot.send_document(
            chat_id, FSInputFile(path, filename=filename), caption=caption, reply_markup=result_kb(kind, order_id)
        )
    finally:
        path.unlink(missing_ok=True)


# ---------------------------------------------------------------- tahrirlash

@router.callback_query(F.data.startswith("edit:"))
async def edit_work(cb: CallbackQuery, bot: Bot, db: Database, ai: AIClient, settings: Settings) -> None:
    try:
        _, mode, raw_id = cb.data.split(":")
        order_id = int(raw_id)
    except ValueError:
        await cb.answer()
        return
    if mode not in EDIT_MODES:
        await cb.answer()
        return
    order = await _load_own(cb, db, order_id)
    if not order:
        return
    data, content = _payload_parts(order)
    if data["kind"] == "taqdimot":
        await cb.answer(T.EDIT_UNSUPPORTED, show_alert=True)
        return
    uid = cb.from_user.id
    if uid in ACTIVE:
        await cb.answer(T.BUSY, show_alert=True)
        return
    await cb.answer()

    built = await light_job(
        cb.message, bot, db, settings, uid, "edit", data["topic"],
        lambda: edit_order(ai, data, content, mode, settings.out_dir),
        "✏️ Matn qayta yozilmoqda…", timeout=EDIT_TIMEOUT_S,
    )
    if built is None:
        return
    await db.update_payload(order_id, {"data": data, "content": built.content})
    await send_built(bot, cb.message.chat.id, built.path, built.filename, T.EDIT_CAPTION, data["kind"], order_id)


@router.callback_query(F.data.startswith("theme:"))
async def change_theme(cb: CallbackQuery, bot: Bot, db: Database, settings: Settings) -> None:
    try:
        _, theme, raw_id = cb.data.split(":")
        order_id = int(raw_id)
    except ValueError:
        await cb.answer()
        return
    if theme not in THEMES:
        await cb.answer()
        return
    order = await _load_own(cb, db, order_id)
    if not order:
        return
    data, content = _payload_parts(order)
    if data["kind"] != "taqdimot":
        await cb.answer()
        return
    await cb.answer()
    data = {**data, "theme": theme}
    try:  # AI ishlatilmaydi: saqlangan mazmundan qayta yig‘iladi (bepul, limitsiz)
        path, filename = await asyncio.to_thread(render_order, data, content, settings.out_dir)
    except Exception:
        log.exception("Dizaynni almashtirib bo‘lmadi (order=%s)", order_id)
        await cb.message.answer(T.FAILED)
        return
    await db.update_payload(order_id, {"data": data, "content": content})
    await send_built(bot, cb.message.chat.id, path, filename, T.THEME_CAPTION, "taqdimot", order_id)


# ---------------------------------------------------------------- himoya savollari

@router.callback_query(F.data.startswith("def:"))
async def defense_for_work(cb: CallbackQuery, bot: Bot, db: Database, ai: AIClient, settings: Settings) -> None:
    try:
        order_id = int(cb.data.split(":", 1)[1])
    except ValueError:
        await cb.answer()
        return
    order = await _load_own(cb, db, order_id)
    if not order:
        return
    data, content = _payload_parts(order)
    if cb.from_user.id in ACTIVE:
        await cb.answer(T.BUSY, show_alert=True)
        return
    await cb.answer()
    text = await light_job(
        cb.message, bot, db, settings, cb.from_user.id, "defense", data["topic"],
        lambda: make_defense(ai, data["subject"], data["topic"], outline_of(data["kind"], content), data["lang"]),
        T.TOOL_THINKING,
    )
    if text is None:
        return
    await send_plain(cb.message, T.DEFENSE_HEADER + text)
    await cb.message.answer(T.DEFENSE_FOOTER)


# ---------------------------------------------------------------- mening ishlarim

async def show_works(message: Message, db: Database, uid: int) -> None:
    works = await db.list_works(uid)
    if not works:
        await message.answer(T.WORKS_EMPTY)
        return
    await message.answer(T.WORKS_TITLE, reply_markup=works_kb(works, fmt_date))


@router.callback_query(F.data.startswith("work:"))
async def resend_work(cb: CallbackQuery, bot: Bot, db: Database, settings: Settings) -> None:
    try:
        order_id = int(cb.data.split(":", 1)[1])
    except ValueError:
        await cb.answer()
        return
    order = await _load_own(cb, db, order_id)
    if not order:
        return
    data, content = _payload_parts(order)
    await cb.answer()
    try:
        path, filename = await asyncio.to_thread(render_order, data, content, settings.out_dir)
    except Exception:
        log.exception("Ishni qayta yig‘ib bo‘lmadi (order=%s)", order_id)
        await cb.message.answer(T.FAILED)
        return
    await send_built(bot, cb.message.chat.id, path, filename, T.WORK_SENT, data["kind"], order_id)
