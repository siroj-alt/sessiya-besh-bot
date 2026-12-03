"""Qo‘shimcha imkoniyatlar: ma’ruzadan (konspekt/shpargalka/savol-javob/quiz), savol-masala (matn/rasm/ovoz),
asboblar (himoya savollari, quiz, tarjima, adabiyotlar formati)."""
from __future__ import annotations

import asyncio
import io
import logging
import uuid
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from .. import texts as T
from ..ai import AIClient
from ..config import Settings
from ..db import Database
from ..generators.docx_builder import build_notes_docx, build_text_docx
from ..generators.files import FileError, extract_text
from ..generators.study import (
    MAX_MATERIAL_CHARS,
    REF_STYLES,
    QuizQ,
    format_refs,
    make_defense,
    make_notes,
    make_qa,
    make_quiz,
    solve,
    translate_text,
)
from ..generators.text_utils import safe_filename
from ..keyboards import lang_pick_kb, lecture_kb, quiz_count_kb, refs_style_kb, tools_kb
from ..states import AskFlow, LectureFlow, ToolFlow
from .common import ACTIVE, esc, light_job, send_plain

log = logging.getLogger(__name__)
router = Router()

TEXT = F.text & ~F.text.in_(T.MENU_BUTTONS)
MAX_LECTURE_PHOTOS = 4
MAX_TRANSLATE_CHARS = 20000
POLL_DELAY_S = 0.4  # viktorina savollari orasidagi pauza (flood himoyasi)
INLINE_TRANSLATION_MAX = 3500  # shundan uzun tarjima DOCX fayl bo‘lib yuboriladi
_locks: dict[int, asyncio.Lock] = {}


def _lock(uid: int) -> asyncio.Lock:
    return _locks.setdefault(uid, asyncio.Lock())


async def _download(bot: Bot, file_id: str) -> bytes:
    buf = io.BytesIO()
    await bot.download(file_id, destination=buf)
    return buf.getvalue()


async def _read_document(bot: Bot, message: Message) -> str:
    """Yuborilgan fayldan matn oladi. Muammo bo‘lsa FileError (matni foydalanuvchiga ko‘rsatiladi)."""
    doc = message.document
    if doc.file_size and doc.file_size > 15 * 1024 * 1024:
        raise FileError(T.FILE_TOO_BIG)
    name = doc.file_name or ""
    if not name.lower().endswith((".pdf", ".docx", ".pptx", ".txt", ".md")):
        raise FileError(T.FILE_BAD_TYPE)
    data = await _download(bot, doc.file_id)
    return await asyncio.to_thread(extract_text, data, name)


async def send_quiz(bot: Bot, chat_id: int, quiz: list[QuizQ]) -> None:
    """Telegram viktorina (quiz) so‘rovnomalarini ketma-ket yuboradi."""
    for q in quiz:
        try:
            await bot.send_poll(
                chat_id,
                question=esc(q.question),
                options=q.options,
                type="quiz",
                correct_option_id=q.correct,
                explanation=esc(q.explanation) if q.explanation else None,
                is_anonymous=False,
            )
        except TelegramAPIError:
            log.warning("Viktorina savolini yuborib bo‘lmadi", exc_info=True)
        await asyncio.sleep(POLL_DELAY_S)


def _qa_text(items: list[tuple[str, str]]) -> str:
    return T.QA_HEADER + "\n\n".join(f"{i}. {q}\nJavob: {a}" for i, (q, a) in enumerate(items, 1))


# ================================================================ MA’RUZADAN

async def begin_lecture(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(LectureFlow.collecting)
    await state.update_data(text="", file_ids=[])
    await message.answer(T.LECTURE_PROMPT.format(photos=MAX_LECTURE_PHOTOS))


async def _lecture_added(message: Message, state: FSMContext, extra_text: str = "", file_id: str | None = None) -> None:
    async with _lock(message.from_user.id):
        data = await state.get_data()
        text = (data.get("text", "") + ("\n\n" if data.get("text") else "") + extra_text).strip()
        ids = list(data.get("file_ids", []))
        note = ""
        if len(text) > MAX_MATERIAL_CHARS:
            text = text[:MAX_MATERIAL_CHARS]
            note = T.LECTURE_TRUNC.format(n=MAX_MATERIAL_CHARS)
        if file_id:
            if len(ids) >= MAX_LECTURE_PHOTOS:
                await message.answer(f"Ko‘pi bilan {MAX_LECTURE_PHOTOS} ta rasm. Tugmalardan birini tanlang 👇", reply_markup=lecture_kb())
                return
            ids.append(file_id)
        await state.update_data(text=text, file_ids=ids)
    await message.answer(T.LECTURE_GOT.format(chars=len(text), photos=len(ids)) + note, reply_markup=lecture_kb())


@router.message(LectureFlow.collecting, F.document)
async def lecture_document(message: Message, state: FSMContext, bot: Bot) -> None:
    try:
        text = await _read_document(bot, message)
    except FileError as exc:
        await message.answer(str(exc))
        return
    await _lecture_added(message, state, extra_text=text)


@router.message(LectureFlow.collecting, F.photo)
async def lecture_photo(message: Message, state: FSMContext) -> None:
    await _lecture_added(
        message, state, extra_text=(message.caption or "").strip(), file_id=message.photo[-1].file_id
    )


@router.message(LectureFlow.collecting, TEXT)
async def lecture_text(message: Message, state: FSMContext) -> None:
    await _lecture_added(message, state, extra_text=message.text.strip())


@router.callback_query(LectureFlow.collecting, F.data.in_({"lec:notes", "lec:cheat", "lec:qa", "lec:quiz"}))
async def lecture_action(
    cb: CallbackQuery, state: FSMContext, bot: Bot, db: Database, ai: AIClient, settings: Settings
) -> None:
    action = cb.data.split(":", 1)[1]
    uid = cb.from_user.id
    async with _lock(uid):
        data = await state.get_data()
    text, ids = data.get("text", ""), list(data.get("file_ids", []))
    if not text and not ids:
        await cb.answer(T.LECTURE_NEED, show_alert=True)
        return
    if uid in ACTIVE:
        await cb.answer(T.BUSY, show_alert=True)
        return
    await cb.answer()

    async def media():
        return [(await _download(bot, fid), "image/jpeg") for fid in ids] or None

    topic = (text[:60] or "[ma’ruza rasmi]")
    out_dir: Path = settings.out_dir

    if action in ("notes", "cheat"):
        kind = "konspekt" if action == "notes" else "shpargalka"

        async def work():
            notes = await make_notes(ai, text, kind, await media())
            path = out_dir / f"{uuid.uuid4().hex}.docx"
            await asyncio.to_thread(build_notes_docx, path, notes.title, notes.sections, kind == "shpargalka")
            return path, f"{kind}_{safe_filename(notes.title)}.docx"

        res = await light_job(cb.message, bot, db, settings, uid, kind, topic, work, T.NOTES_THINKING)
        if res:
            path, name = res
            try:
                await cb.message.answer_document(
                    FSInputFile(path, filename=name),
                    caption=T.NOTES_CAPTION if kind == "konspekt" else T.CHEAT_CAPTION,
                )
            finally:
                path.unlink(missing_ok=True)

    elif action == "qa":
        async def work():
            return await make_qa(ai, text, 12, await media())

        items = await light_job(cb.message, bot, db, settings, uid, "qa", topic, work, T.NOTES_THINKING)
        if items:
            await send_plain(cb.message, _qa_text(items))

    else:  # quiz
        async def work():
            return await make_quiz(ai, text, 10, await media())

        quiz = await light_job(cb.message, bot, db, settings, uid, "quiz", topic, work, T.NOTES_THINKING)
        if quiz:
            await cb.message.answer(T.QUIZ_INTRO.format(n=len(quiz)))
            await send_quiz(bot, cb.message.chat.id, quiz)

    await cb.message.answer(T.LECTURE_MORE, reply_markup=lecture_kb())


# ================================================================ SAVOL / MASALA

async def begin_ask(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AskFlow.waiting)
    await message.answer(T.ASK_PROMPT)


@router.message(AskFlow.waiting, F.photo | F.voice | F.audio | TEXT)
async def ask_question(
    message: Message, state: FSMContext, bot: Bot, db: Database, ai: AIClient, settings: Settings
) -> None:
    uid = message.from_user.id
    media: list[tuple[bytes, str]] = []
    text = (message.text or message.caption or "").strip() or None
    kind_label = "matn"
    try:
        if message.photo:
            media.append((await _download(bot, message.photo[-1].file_id), "image/jpeg"))
            kind_label = "rasm"
        elif message.voice:
            media.append((await _download(bot, message.voice.file_id), "audio/ogg"))
            kind_label = "ovoz"
        elif message.audio:
            media.append((await _download(bot, message.audio.file_id), message.audio.mime_type or "audio/mpeg"))
            kind_label = "ovoz"
    except TelegramAPIError:
        await message.answer(T.FAILED)
        return

    answer = await light_job(
        message, bot, db, settings, uid, "ask", f"[{kind_label}] {text or ''}"[:200],
        lambda: solve(ai, text, media or None), T.ASK_THINKING,
    )
    if answer:
        await send_plain(message, answer)


# ================================================================ ASBOBLAR

async def show_tools(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(T.TOOLS_MENU, reply_markup=tools_kb())


async def _tool_start(cb: CallbackQuery, state: FSMContext, next_state, prompt: str) -> None:
    await state.clear()
    await state.set_state(next_state)
    await cb.message.edit_text(prompt)
    await cb.answer()


@router.callback_query(F.data == "tool:defense")
async def tool_defense(cb: CallbackQuery, state: FSMContext) -> None:
    await _tool_start(cb, state, ToolFlow.defense, T.DEFENSE_PROMPT)


@router.callback_query(F.data == "tool:quiz")
async def tool_quiz(cb: CallbackQuery, state: FSMContext) -> None:
    await _tool_start(cb, state, ToolFlow.quiz_topic, T.QUIZ_TOPIC_PROMPT)


@router.callback_query(F.data == "tool:translate")
async def tool_translate(cb: CallbackQuery, state: FSMContext) -> None:
    await _tool_start(cb, state, ToolFlow.tr_wait, T.TRANSLATE_PROMPT.format(chars=MAX_TRANSLATE_CHARS))


@router.callback_query(F.data == "tool:refs")
async def tool_refs(cb: CallbackQuery, state: FSMContext) -> None:
    await _tool_start(cb, state, ToolFlow.refs_wait, T.REFS_PROMPT)


# ---- himoya savollari
@router.message(ToolFlow.defense, TEXT)
async def defense_topic(
    message: Message, state: FSMContext, bot: Bot, db: Database, ai: AIClient, settings: Settings
) -> None:
    topic = message.text.strip()
    if len(topic) < 3:
        await message.answer(T.TOO_SHORT)
        return
    if len(topic) > 300:
        await message.answer(T.TOO_LONG.format(limit=300))
        return
    text = await light_job(
        message, bot, db, settings, message.from_user.id, "defense", topic,
        lambda: make_defense(ai, "", topic, "", None), T.TOOL_THINKING,
    )
    if text:
        await state.clear()
        await send_plain(message, T.DEFENSE_HEADER + text)
        await message.answer(T.DEFENSE_FOOTER)


# ---- quiz (mavzu bo‘yicha)
@router.message(ToolFlow.quiz_topic, TEXT)
async def quiz_topic(message: Message, state: FSMContext) -> None:
    topic = message.text.strip()
    if len(topic) < 3:
        await message.answer(T.TOO_SHORT)
        return
    if len(topic) > 300:
        await message.answer(T.TOO_LONG.format(limit=300))
        return
    await state.update_data(topic=topic)
    await state.set_state(ToolFlow.quiz_count)
    await message.answer(T.QUIZ_COUNT_PROMPT, reply_markup=quiz_count_kb())


@router.callback_query(ToolFlow.quiz_count, F.data.startswith("qz:"))
async def quiz_go(
    cb: CallbackQuery, state: FSMContext, bot: Bot, db: Database, ai: AIClient, settings: Settings
) -> None:
    try:
        n = int(cb.data.split(":", 1)[1])
    except ValueError:
        await cb.answer()
        return
    if n not in (5, 10, 15):
        await cb.answer()
        return
    topic = (await state.get_data()).get("topic", "")
    await cb.answer()
    quiz = await light_job(
        cb.message, bot, db, settings, cb.from_user.id, "quiz", topic,
        lambda: make_quiz(ai, topic, n, topic_only=True), T.TOOL_THINKING,
    )
    if quiz:
        await state.clear()
        await cb.message.answer(T.QUIZ_INTRO.format(n=len(quiz)))
        await send_quiz(bot, cb.message.chat.id, quiz)


# ---- tarjima
@router.message(ToolFlow.tr_wait, F.document)
async def translate_file(message: Message, state: FSMContext, bot: Bot) -> None:
    try:
        text = await _read_document(bot, message)
    except FileError as exc:
        await message.answer(str(exc))
        return
    await _translate_got_text(message, state, text)


@router.message(ToolFlow.tr_wait, TEXT)
async def translate_text_msg(message: Message, state: FSMContext) -> None:
    await _translate_got_text(message, state, message.text.strip())


async def _translate_got_text(message: Message, state: FSMContext, text: str) -> None:
    if len(text) < 2:
        await message.answer(T.TOO_SHORT)
        return
    note = ""
    if len(text) > MAX_TRANSLATE_CHARS:
        text = text[:MAX_TRANSLATE_CHARS]
        note = T.LECTURE_TRUNC.format(n=MAX_TRANSLATE_CHARS)
    await state.update_data(tr_text=text)
    await state.set_state(ToolFlow.tr_lang)
    await message.answer(f"{T.TRANSLATE_LANG}{note}", reply_markup=lang_pick_kb("trl"))


@router.callback_query(ToolFlow.tr_lang, F.data.startswith("trl:"))
async def translate_go(
    cb: CallbackQuery, state: FSMContext, bot: Bot, db: Database, ai: AIClient, settings: Settings
) -> None:
    lang = cb.data.split(":", 1)[1]
    if lang not in T.LANG_NAMES:
        await cb.answer()
        return
    text = (await state.get_data()).get("tr_text", "")
    if not text:
        await cb.answer(T.STALE_BUTTON, show_alert=True)
        return
    await cb.answer()
    out = await light_job(
        cb.message, bot, db, settings, cb.from_user.id, "translate", text[:80],
        lambda: translate_text(ai, text, lang), T.TOOL_THINKING, timeout=600,
    )
    if not out:
        return
    await state.clear()
    if len(out) <= INLINE_TRANSLATION_MAX:
        await send_plain(cb.message, out)
        return
    path = settings.out_dir / f"{uuid.uuid4().hex}.docx"
    await asyncio.to_thread(build_text_docx, path, "", out)
    try:
        await cb.message.answer_document(FSInputFile(path, filename=f"tarjima_{lang}.docx"), caption=T.TRANSLATE_CAPTION)
    finally:
        path.unlink(missing_ok=True)


# ---- adabiyotlar formati
@router.message(ToolFlow.refs_wait, TEXT)
async def refs_text(message: Message, state: FSMContext) -> None:
    raw = message.text.strip()
    if len(raw) < 10:
        await message.answer(T.TOO_SHORT)
        return
    if len(raw) > 6000:
        await message.answer(T.TOO_LONG.format(limit=6000))
        return
    await state.update_data(refs_raw=raw)
    await state.set_state(ToolFlow.refs_style)
    await message.answer(T.REFS_STYLE, reply_markup=refs_style_kb())


@router.callback_query(ToolFlow.refs_style, F.data.startswith("refs:"))
async def refs_go(
    cb: CallbackQuery, state: FSMContext, bot: Bot, db: Database, ai: AIClient, settings: Settings
) -> None:
    style = cb.data.split(":", 1)[1]
    if style not in REF_STYLES:
        await cb.answer()
        return
    raw = (await state.get_data()).get("refs_raw", "")
    if not raw:
        await cb.answer(T.STALE_BUTTON, show_alert=True)
        return
    await cb.answer()
    out = await light_job(
        cb.message, bot, db, settings, cb.from_user.id, "refs", raw[:80],
        lambda: format_refs(ai, raw, style), T.TOOL_THINKING,
    )
    if out:
        await state.clear()
        await send_plain(cb.message, T.REFS_HEADER.format(style=T.REFS_STYLE_NAMES[style]) + out)
