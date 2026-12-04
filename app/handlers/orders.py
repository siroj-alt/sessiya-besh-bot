"""Buyurtmalar: referat, mustaqil ish, taqdimot, yozma ish (oraliq nazorat) va test (rasm bo‘yicha javoblar)."""
from __future__ import annotations

import asyncio
import io
import logging
import re
import time
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from .. import billing
from .. import texts as T
from ..ai import AIClient
from ..config import Settings
from ..db import Database
from ..generators.exam import answer_test
from ..generators.written import parse_plan
from ..keyboards import (
    SIZE_RANGE,
    SIZES,
    cancel_only_kb,
    confirm_kb,
    density_kb,
    exam_menu_kb,
    lang_kb,
    plan_skip_kb,
    result_kb,
    size_kb,
    skip_kb,
    test_go_kb,
)
from ..pipeline import produce_order
from ..states import ExamFlow, Flow
from .common import (
    ACTIVE,
    deny_limit,
    esc,
    fail_text,
    light_job,
    notify_referral,
    safe_delete,
    safe_edit,
    send_plain,
    spawn,
)

log = logging.getLogger(__name__)
router = Router()

KIND_BUTTONS = {T.BTN_REFERAT: "referat", T.BTN_MUSTAQIL: "mustaqil", T.BTN_TAQDIMOT: "taqdimot"}
LIMITS = {"subject": 100, "topic": 300, "topic_mustaqil": 1500, "titul": 400, "plan": 1500}
MAX_TEST_PHOTOS = 6
ORDER_TIMEOUT_S = 900  # bitta buyurtma uchun maksimal vaqt
TEST_TIMEOUT_S = 300
_collect_locks: dict[int, asyncio.Lock] = {}  # albom rasmlari bir vaqtda kelganda ro‘yxat buzilmasligi uchun
TEXT = F.text & ~F.text.in_(T.MENU_BUTTONS)  # menyu tugmalari holat matni sifatida qabul qilinmasin


def _unit(kind: str) -> str:
    return "slayd" if kind == "taqdimot" else "bet"


def _topic_prompt(kind: str) -> str:
    return {
        "referat": T.ASK_TOPIC_REFERAT,
        "mustaqil": T.ASK_TOPIC_MUSTAQIL,
        "taqdimot": T.ASK_TOPIC_TAQDIMOT,
        "yozma": T.ASK_WRITTEN_TOPIC,
    }[kind]


def _summary(d: dict) -> str:
    lines = [
        T.CONFIRM_TITLE,
        "",
        f"<b>{T.KIND_NAMES[d['kind']]}</b>",
        f"Fan: {esc(d['subject'])}",
        f"Mavzu: {esc(d['topic'][:200])}{'…' if len(d['topic']) > 200 else ''}",
        f"Hajm: {d['size']} {_unit(d['kind'])}",
    ]
    if d["kind"] == "taqdimot":
        lines.append(f"Ma’lumot: {T.DENSITY_NAMES[d.get('density', 'mid')]}")
    lines += [
        f"Til: {T.LANG_NAMES[d['lang']]}",
    ]
    if d["kind"] == "yozma":
        plan = d.get("plan") or []
        lines.append(f"Reja: {len(plan)} band" if plan else "Reja: o‘zim tuzaman")
    else:
        lines.append("Titul ma’lumoti: " + ("kiritildi" if d.get("titul") else "yo‘q"))
    return "\n".join(lines)


# ---------------------------------------------------------------- boshlash (menyudan chaqiriladi)

async def begin_order(message: Message, state: FSMContext, db: Database, settings: Settings, uid: int, kind: str) -> None:
    await state.clear()
    if uid in ACTIVE:
        await message.answer(T.BUSY)
        return
    if not await billing.can_order(db, settings, uid, kind):
        await deny_limit(message, kind)
        return
    await state.update_data(kind=kind)
    await state.set_state(Flow.subject)
    await message.answer(T.ASK_SUBJECT)


async def show_exam_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(T.EXAM_MENU, reply_markup=exam_menu_kb())


# ---------------------------------------------------------------- oraliq nazorat

@router.callback_query(F.data == "exam:written")
async def exam_written_start(cb: CallbackQuery, state: FSMContext, db: Database, settings: Settings) -> None:
    await state.clear()
    uid = cb.from_user.id
    if uid in ACTIVE:
        await cb.answer(T.BUSY, show_alert=True)
        return
    if not await billing.can_order(db, settings, uid, "yozma"):
        await cb.answer()
        await deny_limit(cb.message, "yozma")
        return
    await state.update_data(kind="yozma")
    await state.set_state(Flow.subject)
    await cb.message.edit_text(T.ASK_SUBJECT)
    await cb.answer()


@router.callback_query(F.data == "exam:test")
async def exam_test_start(cb: CallbackQuery, state: FSMContext, db: Database, settings: Settings) -> None:
    await state.clear()
    uid = cb.from_user.id
    if uid in ACTIVE:
        await cb.answer(T.BUSY, show_alert=True)
        return
    if not await billing.can_order(db, settings, uid, "exam"):
        await cb.answer()
        await deny_limit(cb.message, "exam")
        return
    await state.set_state(ExamFlow.collecting)
    await state.update_data(file_ids=[], texts=[])
    await cb.message.edit_text(T.EXAM_TEST_PROMPT.format(max=MAX_TEST_PHOTOS))
    await cb.answer()


@router.message(ExamFlow.collecting, F.photo | TEXT)
async def test_collect(message: Message, state: FSMContext) -> None:
    uid = message.from_user.id
    lock = _collect_locks.setdefault(uid, asyncio.Lock())
    async with lock:
        data = await state.get_data()
        ids: list[str] = list(data.get("file_ids", []))
        texts: list[str] = list(data.get("texts", []))
        if message.photo:
            if len(ids) >= MAX_TEST_PHOTOS:
                await message.answer(T.EXAM_TOO_MANY.format(max=MAX_TEST_PHOTOS), reply_markup=test_go_kb())
                return
            ids.append(message.photo[-1].file_id)  # eng katta o‘lcham
            if message.caption:
                texts.append(message.caption.strip())
        else:
            texts.append(message.text.strip())
        await state.update_data(file_ids=ids, texts=texts)
    await message.answer(T.EXAM_COLLECTED.format(photos=len(ids), texts=len(texts)), reply_markup=test_go_kb())


@router.callback_query(ExamFlow.collecting, F.data == "test:go")
async def test_go(
    cb: CallbackQuery, state: FSMContext, bot: Bot, db: Database, ai: AIClient, settings: Settings
) -> None:
    uid = cb.from_user.id
    async with _collect_locks.setdefault(uid, asyncio.Lock()):
        data = await state.get_data()
    ids: list[str] = data.get("file_ids", [])
    texts: list[str] = data.get("texts", [])
    if not ids and not texts:
        await cb.answer(T.EXAM_NEED_CONTENT, show_alert=True)
        return
    if uid in ACTIVE:
        await cb.answer(T.BUSY, show_alert=True)
        return
    await cb.answer()

    async def work() -> str:
        images: list[tuple[bytes, str]] = []
        for file_id in ids:
            buf = io.BytesIO()
            await bot.download(file_id, destination=buf)
            images.append((buf.getvalue(), "image/jpeg"))  # Telegram rasmlari JPEG
        return await answer_test(ai, "\n\n".join(texts) or None, images)

    answer = await light_job(
        cb.message, bot, db, settings, uid, "exam", "\n".join(texts) or "[test rasmi]",
        work, T.EXAM_THINKING, timeout=TEST_TIMEOUT_S,
    )
    if answer is None:
        return  # holat saqlanadi: foydalanuvchi qayta urinib ko‘ra oladi
    await state.clear()
    _collect_locks.pop(uid, None)
    await send_plain(cb.message, answer)
    await cb.message.answer(T.EXAM_TEST_FOOTER)


# ---------------------------------------------------------------- buyurtma bosqichlari

@router.message(Flow.subject, TEXT)
async def got_subject(message: Message, state: FSMContext) -> None:
    text = message.text.strip()
    if len(text) < 2:
        await message.answer(T.TOO_SHORT)
        return
    if len(text) > LIMITS["subject"]:
        await message.answer(T.TOO_LONG.format(limit=LIMITS["subject"]))
        return
    await state.update_data(subject=text)
    kind = (await state.get_data())["kind"]
    await state.set_state(Flow.topic)
    await message.answer(_topic_prompt(kind))


async def _ask_size(message: Message, state: FSMContext, kind: str) -> None:
    await state.set_state(Flow.size)
    ask = {"taqdimot": T.ASK_SIZE_SLIDES, "yozma": T.ASK_WRITTEN_SIZE}.get(kind, T.ASK_SIZE_PAGES)
    await message.answer(ask, reply_markup=size_kb(kind))


@router.message(Flow.plan, TEXT)
async def got_plan(message: Message, state: FSMContext) -> None:
    text = message.text.strip()
    if len(text) > LIMITS["plan"]:
        await message.answer(T.TOO_LONG.format(limit=LIMITS["plan"]))
        return
    plan = parse_plan(text)
    if not plan:
        await message.answer(T.TOO_SHORT)
        return
    await state.update_data(plan=plan)
    await _ask_size(message, state, "yozma")


@router.callback_query(Flow.plan, F.data == "plan:skip")
async def skip_plan(cb: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(plan=[])
    await state.set_state(Flow.size)
    await cb.message.edit_text(T.ASK_WRITTEN_SIZE, reply_markup=size_kb("yozma"))
    await cb.answer()


@router.message(Flow.topic, TEXT)
async def got_topic(message: Message, state: FSMContext) -> None:
    text = message.text.strip()
    kind = (await state.get_data())["kind"]
    limit = LIMITS["topic_mustaqil"] if kind == "mustaqil" else LIMITS["topic"]
    if len(text) < 3:
        await message.answer(T.TOO_SHORT)
        return
    if len(text) > limit:
        await message.answer(T.TOO_LONG.format(limit=limit))
        return
    await state.update_data(topic=text)
    if kind == "yozma":
        await state.set_state(Flow.plan)
        await message.answer(T.ASK_WRITTEN_PLAN, reply_markup=plan_skip_kb())
        return
    await _ask_size(message, state, kind)


def _size_hint(kind: str) -> dict:
    lo, hi = SIZE_RANGE[kind]
    return {"unit": _unit(kind), "lo": lo, "hi": hi, "example": min(hi, max(lo, 18 if kind == "taqdimot" else 7))}


def parse_size(text: str) -> int | None:
    """«15», «15 ta», «15 slayd», «  15-bet» kabi yozuvlardan sonni oladi."""
    m = re.match(r"\s*(\d{1,3})(?!\d)", text)
    return int(m.group(1)) if m else None


async def _after_size(target: Message, state: FSMContext, kind: str, edit: bool) -> None:
    """Hajm tanlangach: taqdimotda — ma’lumot miqdori, qolganlarida — til."""
    if kind == "taqdimot":
        await state.set_state(Flow.density)
        text, kb = T.ASK_DENSITY, density_kb()
    else:
        await state.set_state(Flow.lang)
        text, kb = T.ASK_LANG, lang_kb()
    if edit:
        await target.edit_text(text, reply_markup=kb)
    else:
        await target.answer(text, reply_markup=kb)


@router.callback_query(Flow.size, F.data.startswith("size:"))
async def got_size(cb: CallbackQuery, state: FSMContext) -> None:
    kind = (await state.get_data())["kind"]
    value = cb.data.split(":", 1)[1]
    if value == "custom":
        await state.set_state(Flow.size_custom)
        await cb.message.edit_text(T.ASK_SIZE_CUSTOM.format(**_size_hint(kind)), reply_markup=cancel_only_kb())
        await cb.answer()
        return
    try:
        n = int(value)
    except ValueError:
        await cb.answer()
        return
    if n not in SIZES[kind]:
        await cb.answer()
        return
    await state.update_data(size=n)
    await _after_size(cb.message, state, kind, edit=True)
    await cb.answer()


@router.message(Flow.size_custom, TEXT)
async def got_size_custom(message: Message, state: FSMContext) -> None:
    kind = (await state.get_data())["kind"]
    lo, hi = SIZE_RANGE[kind]
    n = parse_size(message.text)
    if n is None or not lo <= n <= hi:
        await message.answer(T.SIZE_BAD.format(**_size_hint(kind)), reply_markup=cancel_only_kb())
        return
    await state.update_data(size=n)
    await _after_size(message, state, kind, edit=False)


@router.callback_query(Flow.density, F.data.startswith("dens:"))
async def got_density(cb: CallbackQuery, state: FSMContext) -> None:
    density = cb.data.split(":", 1)[1]
    if density not in T.DENSITY_NAMES:
        await cb.answer()
        return
    await state.update_data(density=density)
    await state.set_state(Flow.lang)
    await cb.message.edit_text(T.ASK_LANG, reply_markup=lang_kb())
    await cb.answer()


@router.callback_query(Flow.lang, F.data.startswith("lang:"))
async def got_lang(cb: CallbackQuery, state: FSMContext) -> None:
    lang = cb.data.split(":", 1)[1]
    if lang not in T.LANG_NAMES:
        await cb.answer()
        return
    await state.update_data(lang=lang)
    data = await state.get_data()
    if data["kind"] == "yozma":  # yozma ishda titul kerak emas
        await _show_confirm(cb.message, state, edit=True)
        await cb.answer()
        return
    await state.set_state(Flow.titul)
    ask = T.ASK_TITUL_DECK if data["kind"] == "taqdimot" else T.ASK_TITUL_DOC
    await cb.message.edit_text(ask, reply_markup=skip_kb())
    await cb.answer()


async def _show_confirm(target: Message, state: FSMContext, edit: bool) -> None:
    data = await state.get_data()
    await state.set_state(Flow.confirm)
    if edit:
        await target.edit_text(_summary(data), reply_markup=confirm_kb())
    else:
        await target.answer(_summary(data), reply_markup=confirm_kb())


@router.message(Flow.titul, TEXT)
async def got_titul(message: Message, state: FSMContext) -> None:
    text = message.text.strip()
    if len(text) > LIMITS["titul"]:
        await message.answer(T.TOO_LONG.format(limit=LIMITS["titul"]))
        return
    await state.update_data(titul=text)
    await _show_confirm(message, state, edit=False)


@router.callback_query(Flow.titul, F.data == "titul:skip")
async def skip_titul(cb: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(titul=None)
    await _show_confirm(cb.message, state, edit=True)
    await cb.answer()


@router.message(StateFilter(Flow.subject, Flow.topic, Flow.plan, Flow.titul, Flow.size_custom))
async def text_only(message: Message) -> None:
    await message.answer(T.TEXT_ONLY)


@router.callback_query(Flow.confirm, F.data == "go")
async def go(cb: CallbackQuery, state: FSMContext, bot: Bot, db: Database, ai: AIClient, settings: Settings) -> None:
    data = await state.get_data()
    await state.clear()
    uid = cb.from_user.id
    if uid in ACTIVE:
        await cb.answer(T.BUSY, show_alert=True)
        return
    order_id = await billing.reserve(db, settings, uid, data["kind"], data["topic"])
    if order_id is None:
        await cb.answer()
        await deny_limit(cb.message, data["kind"])
        return

    ACTIVE.add(uid)
    try:
        await cb.message.edit_text(T.STARTED)
    except Exception:
        ACTIVE.discard(uid)
        await db.fail_order(order_id, "start xabari yuborilmadi")  # limit behuda sarflanmasin
        raise
    await cb.answer()
    await db.set_order_message(order_id, cb.message.chat.id, cb.message.message_id)
    spawn(_run_order(bot, cb.message.chat.id, cb.message.message_id, uid, order_id, data, ai, db, settings))


async def _run_order(
    bot: Bot,
    chat_id: int,
    message_id: int,
    user_id: int,
    order_id: int,
    data: dict,
    ai: AIClient,
    db: Database,
    settings: Settings,
) -> None:
    path: Path | None = None
    last_edit = float("-inf")  # 0.0 emas: time.monotonic() server ishga tushganda kichik bo‘ladi

    async def progress(text: str) -> None:
        nonlocal last_edit
        if time.monotonic() - last_edit < 2.0:  # Telegram limitiga tegmaslik uchun
            return
        last_edit = time.monotonic()
        await safe_edit(bot, chat_id, message_id, text)

    try:
        built = await asyncio.wait_for(produce_order(ai, data, settings.out_dir, progress), ORDER_TIMEOUT_S)
        path = built.path
        caption = {"taqdimot": T.DONE_CAPTION_DECK, "yozma": T.DONE_CAPTION_WRITTEN}.get(data["kind"], T.DONE_CAPTION)
        await bot.send_document(
            chat_id,
            FSInputFile(path, filename=built.filename),
            caption=caption,
            reply_markup=result_kb(data["kind"], order_id),
        )
        info = await billing.complete(db, settings, order_id, {"data": data, "content": built.content})
    except Exception as exc:
        log.exception("Buyurtma bajarilmadi (order=%s, user=%s)", order_id, user_id)
        try:
            await db.fail_order(order_id, f"{type(exc).__name__}: {exc}")
            await safe_edit(bot, chat_id, message_id, fail_text(exc))
        except Exception:
            log.exception("Xato holatini yozib bo‘lmadi (order=%s)", order_id)
        return
    finally:
        ACTIVE.discard(user_id)
        if path:
            path.unlink(missing_ok=True)

    # Fayl yuborildi — qolgani ixtiyoriy tozalash/ma’lumot
    try:
        await notify_referral(bot, info)
        await safe_delete(bot, chat_id, message_id)
        if user_id not in settings.admin_ids:
            await bot.send_message(chat_id, await billing.left_text(db, settings, user_id))
    except Exception:
        log.debug("Yakuniy xabar yuborilmadi", exc_info=True)
