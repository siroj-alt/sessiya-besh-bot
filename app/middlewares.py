"""Har bir xabar/tugma oldidan: foydalanuvchini yozish, taklif (referal) ni qayd etish va majburiy obunani tekshirish."""
from __future__ import annotations

import logging
import re

from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, Message

from . import subs
from . import texts as T
from .billing import get_limits, is_admin
from .keyboards import gate_kb

log = logging.getLogger(__name__)

_REF = re.compile(r"^/start(?:@\w+)?\s+ref_(\d{1,15})\b")
GATE_PASS_CALLBACKS = {"sub:check"}


def parse_ref(event) -> int | None:
    text = getattr(event, "text", None)
    if not isinstance(text, str):
        return None
    m = _REF.match(text)
    return int(m.group(1)) if m else None


class GateMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        user = getattr(event, "from_user", None)
        if user is None or getattr(user, "is_bot", False):
            return await handler(event, data)
        db, settings, bot = data["db"], data["settings"], data["bot"]

        ref = parse_ref(event)
        welcome = (await get_limits(db, settings)).ref_welcome if ref else 0
        is_new = await db.upsert_user(user.id, user.username, user.full_name, ref_by=ref, welcome_bonus=welcome)
        if is_new and ref:
            u = await db.get_user(user.id)
            if u and u.get("ref_by") and welcome:  # taklif haqiqiy bo‘lsa, do‘stga xabar beramiz
                try:
                    await bot.send_message(user.id, T.REF_WELCOME.format(n=welcome))
                except TelegramAPIError:
                    pass

        if is_admin(settings, user.id):
            return await handler(event, data)
        if isinstance(event, CallbackQuery) and event.data in GATE_PASS_CALLBACKS:
            return await handler(event, data)

        missing = await subs.missing_channels(bot, db, user.id)
        if not missing:
            return await handler(event, data)

        await self._block(bot, event, missing)
        return None

    @staticmethod
    async def _block(bot, event, missing: list[dict]) -> None:
        text = T.SUB_REQUIRED
        names = [m["title"] for m in missing if not (m.get("invite_link") or m.get("username"))]
        if names:  # havolasi yo‘q kanallar — hech bo‘lmasa nomini ko‘rsatamiz
            text += "\n\n" + "\n".join(f"📢 {n}" for n in names)
        chat_id = None
        if isinstance(event, CallbackQuery):
            try:
                await event.answer()
            except TelegramAPIError:
                pass
            if event.message:
                chat_id = event.message.chat.id
        elif isinstance(event, Message):
            chat_id = event.chat.id
        if chat_id is not None:
            try:
                await bot.send_message(chat_id, text, reply_markup=gate_kb(missing))
            except TelegramAPIError:
                log.debug("Obuna xabarini yuborib bo‘lmadi", exc_info=True)
