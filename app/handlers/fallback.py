"""Zaxira ishlovchilar — eng oxirida ulanadi. Hech bir handler ushlamagan xabar/tugma shu yerga tushadi."""
from __future__ import annotations

import logging

from aiogram import Bot, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import StateFilter
from aiogram.types import CallbackQuery, ErrorEvent, Message

from .. import texts as T
from ..keyboards import main_menu
from ..states import Flow

log = logging.getLogger(__name__)
router = Router()


@router.message(StateFilter(Flow.size, Flow.lang, Flow.confirm))
async def pick_button(message: Message) -> None:
    await message.answer(T.PICK_BUTTON)


@router.message(StateFilter(None))
async def no_state(message: Message) -> None:
    await message.answer(T.USE_MENU, reply_markup=main_menu())


@router.message()
async def other_state(message: Message) -> None:
    """Boshqa holatda (masalan, fayl kutilayotganda noto‘g‘ri tur yuborilsa)."""
    await message.answer(T.TEXT_ONLY)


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
