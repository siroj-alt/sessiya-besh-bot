"""Asosiy menyu tugmalari, /start, /cancel, profil, bonus (taklif + kanal bonusi) va obuna tekshiruvi.
Bu router BIRINCHI ulanadi: menyu tugmasi har qanday holatdan chiqarib yuboradi."""
from __future__ import annotations

import logging
from urllib.parse import quote

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import billing, subs
from .. import texts as T
from ..config import Settings
from ..db import Database
from ..keyboards import bonus_kb, main_menu
from . import extras, orders, results
from .common import esc

log = logging.getLogger(__name__)
router = Router()


async def bot_username(bot: Bot) -> str:
    return (await bot.me()).username or ""


# ---------------------------------------------------------------- /start, /help, /cancel

@router.message(CommandStart())
@router.message(Command("help"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(T.WELCOME, reply_markup=main_menu())


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(T.CANCELLED, reply_markup=main_menu())


@router.callback_query(F.data == "cancel")
async def cb_cancel(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await cb.message.edit_text(T.CANCELLED)
    await cb.answer()


# ---------------------------------------------------------------- obuna tekshiruvi

@router.callback_query(F.data == "sub:check")
async def sub_check(cb: CallbackQuery, bot: Bot, db: Database) -> None:
    subs.forget(cb.from_user.id)
    missing = await subs.missing_channels(bot, db, cb.from_user.id)
    if missing:
        await cb.answer(T.SUB_NOT_YET, show_alert=True)
        return
    await cb.answer(T.SUB_OK)
    try:
        await cb.message.delete()
    except Exception:  # xabar eskirgan bo‘lishi mumkin
        pass
    await cb.message.answer(T.WELCOME, reply_markup=main_menu())


# ---------------------------------------------------------------- menyu tugmalari

@router.message(F.text.in_(set(orders.KIND_BUTTONS)))
async def btn_kind(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    await orders.begin_order(message, state, db, settings, message.from_user.id, orders.KIND_BUTTONS[message.text])


@router.message(F.text == T.BTN_EXAM)
async def btn_exam(message: Message, state: FSMContext) -> None:
    await orders.show_exam_menu(message, state)


@router.message(F.text == T.BTN_LECTURE)
async def btn_lecture(message: Message, state: FSMContext) -> None:
    await extras.begin_lecture(message, state)


@router.message(F.text == T.BTN_ASK)
async def btn_ask(message: Message, state: FSMContext) -> None:
    await extras.begin_ask(message, state)


@router.message(F.text == T.BTN_TOOLS)
async def btn_tools(message: Message, state: FSMContext) -> None:
    await extras.show_tools(message, state)


@router.message(F.text == T.BTN_WORKS)
async def btn_works(message: Message, state: FSMContext, db: Database) -> None:
    await state.clear()
    await results.show_works(message, db, message.from_user.id)


@router.message(F.text == T.BTN_PROFILE)
async def btn_profile(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    await state.clear()
    uid = message.from_user.id
    await message.answer(
        T.PROFILE_BODY.format(
            name=esc(message.from_user.full_name),
            left=await billing.left_text(db, settings, uid),
            friends=await db.referral_count(uid),
        )
    )


# ---------------------------------------------------------------- bonus

async def _unclaimed_reward_channels(db: Database, uid: int) -> list[dict]:
    claimed = await db.claimed_channels(uid)
    chans = await db.list_channels(only_active=True)
    return [c for c in chans if c["reward"] > 0 and c["id"] not in claimed]


async def show_bonus(target: Message, bot: Bot, db: Database, settings: Settings, uid: int) -> None:
    lim = await billing.get_limits(db, settings)
    user = await db.get_user(uid) or {}
    link = f"https://t.me/{await bot_username(bot)}?start=ref_{uid}"
    text = T.BONUS_TITLE + "\n\n" + T.BONUS_BODY.format(
        bonus=user.get("bonus", 0),
        reward=lim.ref_reward,
        welcome=lim.ref_welcome,
        friends=await db.referral_count(uid),
        link=link,
    )
    unclaimed = await _unclaimed_reward_channels(db, uid)
    if unclaimed:
        text += T.BONUS_CHANNELS
    share = f"https://t.me/share/url?url={quote(link, safe='')}&text={quote(T.SHARE_TEXT)}"
    await target.answer(text, reply_markup=bonus_kb(share, unclaimed), disable_web_page_preview=True)


@router.message(F.text == T.BTN_BONUS)
async def btn_bonus(message: Message, state: FSMContext, bot: Bot, db: Database, settings: Settings) -> None:
    await state.clear()
    await show_bonus(message, bot, db, settings, message.from_user.id)


@router.callback_query(F.data == "go:bonus")
async def cb_go_bonus(cb: CallbackQuery, bot: Bot, db: Database, settings: Settings) -> None:
    await cb.answer()
    await show_bonus(cb.message, bot, db, settings, cb.from_user.id)


@router.callback_query(F.data == "bonus:claim")
async def cb_claim(cb: CallbackQuery, bot: Bot, db: Database) -> None:
    uid = cb.from_user.id
    total = 0
    for ch in await _unclaimed_reward_channels(db, uid):
        if await subs.check_member(bot, ch["chat_id"], uid) and await db.claim_channel_bonus(uid, ch["id"], ch["reward"]):
            total += ch["reward"]
    if not total:
        await cb.answer(T.BONUS_NONE, show_alert=True)
        return
    user = await db.get_user(uid) or {}
    await cb.answer()
    await cb.message.answer(T.BONUS_CLAIMED.format(n=total, bonus=user.get("bonus", 0)))
