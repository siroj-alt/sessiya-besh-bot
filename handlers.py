from __future__ import annotations

import asyncio
import html
import io
import logging
import time
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, ErrorEvent, FSInputFile, Message, User

from . import texts as T
from .ai import AIBusy, AIClient
from .config import Settings
from .db import Database
from .generators.exam import answer_test
from .generators.written import parse_plan
from .keyboards import (
    SIZES,
    confirm_kb,
    exam_menu_kb,
    lang_kb,
    main_menu,
    plan_skip_kb,
    size_kb,
    skip_kb,
    test_go_kb,
)
from .pipeline import produce_order

log = logging.getLogger(__name__)
router = Router()

ACTIVE: set[int] = set()  # hozir buyurtmasi bajarilayotgan foydalanuvchilar
_tasks: set[asyncio.Task] = set()  # fon vazifalarini "axlat yig‘uvchi"dan saqlash uchun

KIND_BUTTONS = {T.BTN_REFERAT: "referat", T.BTN_MUSTAQIL: "mustaqil", T.BTN_TAQDIMOT: "taqdimot"}
LIMITS = {"subject": 100, "topic": 300, "topic_mustaqil": 1500, "titul": 400, "plan": 1500}
MAX_TEST_PHOTOS = 6
ORDER_TIMEOUT_S = 900  # bitta buyurtma uchun maksimal vaqt
TEST_TIMEOUT_S = 300
_collect_locks: dict[int, asyncio.Lock] = {}  # albom rasmlari bir vaqtda kelganda ro‘yxat buzilmasligi uchun


class Flow(StatesGroup):
    subject = State()
    topic = State()
    plan = State()
    size = State()
    lang = State()
    titul = State()
    confirm = State()


class ExamFlow(StatesGroup):
    collecting = State()  # test rasmlari yig‘ilmoqda


# ---------------------------------------------------------------- yordamchilar

async def _touch(db: Database, user: User) -> None:
    await db.upsert_user(user.id, user.username, user.full_name)


async def _left(db: Database, settings: Settings, user_id: int) -> int:
    if user_id in settings.admin_ids:
        return 999
    used = await db.count_today(user_id)
    return max(0, settings.daily_limit - used)


def _unit(kind: str) -> str:
    return "slayd" if kind == "taqdimot" else "bet"


def _topic_prompt(kind: str) -> str:
    return {
        "referat": T.ASK_TOPIC_REFERAT,
        "mustaqil": T.ASK_TOPIC_MUSTAQIL,
        "taqdimot": T.ASK_TOPIC_TAQDIMOT,
        "yozma": T.ASK_WRITTEN_TOPIC,
    }[kind]


def _chunks(text: str, limit: int = 3900) -> list[str]:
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


async def _safe_edit(bot: Bot, chat_id: int, message_id: int, text: str, **kw) -> None:
    try:
        await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id, **kw)
    except TelegramAPIError as e:  # "message is not modified", flood limit va h.k.
        log.debug("edit_message_text e’tiborsiz qoldirildi: %s", e)


async def _safe_delete(bot: Bot, chat_id: int, message_id: int) -> None:
    try:
        await bot.delete_message(chat_id, message_id)
    except TelegramAPIError:
        pass


def _fail_text(exc: BaseException) -> str:
    return T.FAILED_BUSY if isinstance(exc, AIBusy) else T.FAILED


def _summary(d: dict) -> str:
    lines = [
        T.CONFIRM_TITLE,
        "",
        f"<b>{T.KIND_NAMES[d['kind']]}</b>",
        f"Fan: {html.escape(d['subject'])}",
        f"Mavzu: {html.escape(d['topic'][:200])}{'…' if len(d['topic']) > 200 else ''}",
        f"Hajm: {d['size']} {_unit(d['kind'])}",
        f"Til: {T.LANG_NAMES[d['lang']]}",
    ]
    if d["kind"] == "yozma":
        plan = d.get("plan") or []
        lines.append(f"Reja: {len(plan)} band" if plan else "Reja: o‘zim tuzaman")
    else:
        lines.append("Titul ma’lumoti: " + ("kiritildi" if d.get("titul") else "yo‘q"))
    return "\n".join(lines)


# ---------------------------------------------------------------- menyu va umumiy buyruqlar

@router.message(CommandStart())
@router.message(Command("help"))
async def cmd_start(message: Message, state: FSMContext, db: Database) -> None:
    await state.clear()
    await _touch(db, message.from_user)
    await message.answer(T.WELCOME, reply_markup=main_menu())


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(T.CANCELLED, reply_markup=main_menu())


@router.message(Command("stats"))
async def cmd_stats(message: Message, db: Database, settings: Settings) -> None:
    if message.from_user.id not in settings.admin_ids:
        return
    s = await db.stats()
    kinds = ", ".join(f"{k}: {v}" for k, v in s["by_kind"].items()) or "—"
    await message.answer(
        f"👥 Foydalanuvchilar: {s['users']}\n"
        f"✅ Bajarilgan: {kinds}\n"
        f"🕒 Oxirgi 24 soat: {s['last24']} buyurtma, xato: {s['failed24']}"
    )


@router.callback_query(F.data == "cancel")
async def cb_cancel(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await cb.message.edit_text(T.CANCELLED)
    await cb.answer()


@router.message(F.text == T.BTN_PROFILE)
async def profile(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    await state.clear()
    uid = message.from_user.id
    if uid in settings.admin_ids:
        await message.answer("👤 Siz administratorsiz — kunlik limit qo‘llanmaydi.")
        return
    left = await _left(db, settings, uid)
    await message.answer(
        f"👤 {html.escape(message.from_user.full_name)}\n"
        f"Bugungi bepul buyurtmalar: {settings.daily_limit - left}/{settings.daily_limit}\n"
        f"Qoldi: {left}"
    )


@router.message(F.text.in_(set(KIND_BUTTONS)))
async def pick_kind(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    await state.clear()
    uid = message.from_user.id
    await _touch(db, message.from_user)
    if uid in ACTIVE:
        await message.answer(T.BUSY)
        return
    if await _left(db, settings, uid) <= 0:
        await message.answer(T.LIMIT_REACHED)
        return
    await state.update_data(kind=KIND_BUTTONS[message.text])
    await state.set_state(Flow.subject)
    await message.answer(T.ASK_SUBJECT)


# ---------------------------------------------------------------- oraliq nazorat

@router.message(F.text == T.BTN_EXAM)
async def exam_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(T.EXAM_MENU, reply_markup=exam_menu_kb())


async def _check_can_order(cb: CallbackQuery, db: Database, settings: Settings) -> bool:
    uid = cb.from_user.id
    if uid in ACTIVE:
        await cb.answer(T.BUSY, show_alert=True)
        return False
    if await _left(db, settings, uid) <= 0:
        await cb.message.edit_text(T.LIMIT_REACHED)
        await cb.answer()
        return False
    return True


@router.callback_query(F.data == "exam:written")
async def exam_written_start(cb: CallbackQuery, state: FSMContext, db: Database, settings: Settings) -> None:
    await state.clear()
    if not await _check_can_order(cb, db, settings):
        return
    await state.update_data(kind="yozma")
    await state.set_state(Flow.subject)
    await cb.message.edit_text(T.ASK_SUBJECT)
    await cb.answer()


@router.callback_query(F.data == "exam:test")
async def exam_test_start(cb: CallbackQuery, state: FSMContext, db: Database, settings: Settings) -> None:
    await state.clear()
    if not await _check_can_order(cb, db, settings):
        return
    await state.set_state(ExamFlow.collecting)
    await state.update_data(file_ids=[], texts=[])
    await cb.message.edit_text(T.EXAM_TEST_PROMPT.format(max=MAX_TEST_PHOTOS))
    await cb.answer()


@router.message(ExamFlow.collecting, F.photo | (F.text & ~F.text.startswith("/")))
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
    if await _left(db, settings, uid) <= 0:
        await cb.message.edit_text(T.LIMIT_REACHED)
        await cb.answer()
        return

    await state.clear()
    _collect_locks.pop(uid, None)
    ACTIVE.add(uid)
    await cb.answer()
    status = await cb.message.answer(T.EXAM_THINKING)
    order_id = None
    try:
        images: list[tuple[bytes, str]] = []
        for file_id in ids:
            buf = io.BytesIO()
            await bot.download(file_id, destination=buf)
            images.append((buf.getvalue(), "image/jpeg"))  # Telegram rasmlari JPEG
        await _touch(db, cb.from_user)
        order_id = await db.create_order(uid, "exam", ("\n".join(texts) or "[test rasmi]"))
        answer = await asyncio.wait_for(
            answer_test(ai, "\n\n".join(texts) or None, images), TEST_TIMEOUT_S
        )
        await db.finish_order(order_id, "done")
        for part in _chunks(answer):
            await cb.message.answer(part, parse_mode=None)  # model matni HTML emas
        await cb.message.answer(T.EXAM_TEST_FOOTER)
    except Exception as exc:
        log.exception("Test javoblari xato (user=%s)", uid)
        if order_id is not None:
            await db.finish_order(order_id, "failed", f"{type(exc).__name__}: {exc}"[:300])
        await cb.message.answer(_fail_text(exc))
    finally:
        ACTIVE.discard(uid)
        await _safe_delete(bot, status.chat.id, status.message_id)


# ---------------------------------------------------------------- buyurtma bosqichlari

@router.message(Flow.subject, F.text)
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


@router.message(Flow.plan, F.text)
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


@router.message(Flow.topic, F.text)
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


@router.callback_query(Flow.size, F.data.startswith("size:"))
async def got_size(cb: CallbackQuery, state: FSMContext) -> None:
    kind = (await state.get_data())["kind"]
    try:
        n = int(cb.data.split(":", 1)[1])
    except ValueError:
        await cb.answer()
        return
    if n not in SIZES[kind]:
        await cb.answer()
        return
    await state.update_data(size=n)
    await state.set_state(Flow.lang)
    await cb.message.edit_text(T.ASK_LANG, reply_markup=lang_kb())
    await cb.answer()


@router.callback_query(Flow.lang, F.data.startswith("lang:"))
async def got_lang(
    cb: CallbackQuery, state: FSMContext, bot: Bot, db: Database, ai: AIClient, settings: Settings
) -> None:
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


@router.message(Flow.titul, F.text)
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


@router.message(StateFilter(Flow.subject, Flow.topic, Flow.plan, Flow.titul))
async def text_only(message: Message) -> None:
    await message.answer(T.TEXT_ONLY)


@router.callback_query(Flow.confirm, F.data == "go")
async def go(
    cb: CallbackQuery, state: FSMContext, bot: Bot, db: Database, ai: AIClient, settings: Settings
) -> None:
    await _launch(cb, state, bot, db, ai, settings)


# ---------------------------------------------------------------- ishga tushirish

async def _launch(
    cb: CallbackQuery, state: FSMContext, bot: Bot, db: Database, ai: AIClient, settings: Settings
) -> None:
    data = await state.get_data()
    await state.clear()
    uid = cb.from_user.id
    if uid in ACTIVE:
        await cb.answer(T.BUSY, show_alert=True)
        return
    if await _left(db, settings, uid) <= 0:
        await cb.message.edit_text(T.LIMIT_REACHED)
        await cb.answer()
        return

    ACTIVE.add(uid)
    order_id: int | None = None
    try:
        await _touch(db, cb.from_user)
        order_id = await db.create_order(uid, data["kind"], data["topic"])
        await cb.message.edit_text(T.STARTED)
    except Exception as exc:
        ACTIVE.discard(uid)
        if order_id is not None:  # limit behuda sarflanmasin
            await db.finish_order(order_id, "failed", f"{type(exc).__name__}: {exc}"[:300])
        raise
    await cb.answer()

    task = asyncio.create_task(
        _run_order(bot, cb.message.chat.id, cb.message.message_id, uid, order_id, data, ai, db, settings)
    )
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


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
    last_edit = 0.0

    async def progress(text: str) -> None:
        nonlocal last_edit
        if time.monotonic() - last_edit < 2.0:  # Telegram limitiga tegmaslik uchun
            return
        last_edit = time.monotonic()
        await _safe_edit(bot, chat_id, message_id, text)

    try:
        path, filename = await asyncio.wait_for(
            produce_order(ai, data, settings.out_dir, progress), ORDER_TIMEOUT_S
        )
        caption = {
            "taqdimot": T.DONE_CAPTION_DECK,
            "yozma": T.DONE_CAPTION_WRITTEN,
        }.get(data["kind"], T.DONE_CAPTION)
        await bot.send_document(chat_id, FSInputFile(path, filename=filename), caption=caption)
        await db.finish_order(order_id, "done")
    except Exception as exc:
        log.exception("Buyurtma bajarilmadi (order=%s, user=%s)", order_id, user_id)
        try:
            await db.finish_order(order_id, "failed", f"{type(exc).__name__}: {exc}"[:300])
            await _safe_edit(bot, chat_id, message_id, _fail_text(exc))
        except Exception:
            log.exception("Xato holatini yozib bo‘lmadi (order=%s)", order_id)
        return
    finally:
        ACTIVE.discard(user_id)
        if path:
            path.unlink(missing_ok=True)

    # Fayl yuborildi — qolgani ixtiyoriy tozalash/ma’lumot
    try:
        await _safe_delete(bot, chat_id, message_id)
        if user_id not in settings.admin_ids:
            left = await _left(db, settings, user_id)
            await bot.send_message(chat_id, f"Bugun yana {left} ta bepul buyurtma qoldi.")
    except Exception:
        log.debug("Yakuniy xabar yuborilmadi", exc_info=True)


# ---------------------------------------------------------------- zaxira ishlovchilar (eng oxirida)

@router.message(StateFilter(Flow.size, Flow.lang, Flow.confirm))
async def pick_button(message: Message) -> None:
    await message.answer(T.PICK_BUTTON)


@router.message(StateFilter(None))
async def no_state(message: Message) -> None:
    await message.answer(T.USE_MENU, reply_markup=main_menu())


@router.callback_query()
async def stale_button(cb: CallbackQuery) -> None:
    await cb.answer(T.STALE_BUTTON, show_alert=True)


@router.error()
async def on_error(event: ErrorEvent, bot: Bot) -> bool:
    """Kutilmagan xato: logga yozamiz va foydalanuvchiga qisqa xabar beramiz."""
    log.error("Update qayta ishlashda xato", exc_info=event.exception)
    upd = event.update
    chat_id = None
    if upd.message:
        chat_id = upd.message.chat.id
    elif upd.callback_query and upd.callback_query.message:
        chat_id = upd.callback_query.message.chat.id
    if chat_id:
        try:
            await bot.send_message(chat_id, T.UNEXPECTED)
        except TelegramAPIError:
            pass
    return True
