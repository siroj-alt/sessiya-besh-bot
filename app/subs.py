"""Kanallarga obuna: tekshirish, kanalni aniqlash va botning admin huquqini tekshirish."""
from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass

from aiogram.exceptions import TelegramAPIError

from .db import Database

log = logging.getLogger(__name__)

CACHE_TTL_S = 120  # obuna bo‘lgan foydalanuvchini har xabarda qayta tekshirmaslik uchun
NEVER = float("-inf")  # «hali bo‘lmagan» vaqt. 0 emas: time.monotonic() server ishga tushganda 0 dan boshlanishi mumkin
_ok_cache: dict[tuple[int, int], float] = {}
_warned: dict[int, float] = {}  # tekshirib bo‘lmagan kanal haqida logni spam qilmaslik uchun

MEMBER_STATUSES = {"creator", "administrator", "member"}
ADMIN_STATUSES = {"creator", "administrator"}


class ChannelError(Exception):
    """Kanalni qo‘shib bo‘lmadi; matni administratorga ko‘rsatiladi."""


@dataclass
class ChannelInfo:
    chat_id: int
    title: str
    username: str | None
    invite_link: str | None


def _status(member) -> str:
    st = getattr(member, "status", "")
    return str(getattr(st, "value", st))


def channel_url(ch: dict) -> str | None:
    if ch.get("invite_link"):
        return ch["invite_link"]
    if ch.get("username"):
        return f"https://t.me/{ch['username']}"
    return None


async def check_member(bot, chat_id: int, user_id: int) -> bool | None:
    """True — a’zo, False — a’zo emas, None — tekshirib bo‘lmadi (bot kanalda admin emas va h.k.)."""
    try:
        member = await bot.get_chat_member(chat_id, user_id)
    except TelegramAPIError as exc:
        now = time.monotonic()
        if now - _warned.get(chat_id, NEVER) > 600:
            _warned[chat_id] = now
            log.warning("Kanal %s da obunani tekshirib bo‘lmadi (bot adminmi?): %s", chat_id, exc)
        return None
    status = _status(member)
    if status in MEMBER_STATUSES:
        return True
    if status == "restricted":
        return bool(getattr(member, "is_member", False))
    return False


async def _is_ok(bot, chat_id: int, user_id: int) -> bool:
    """Obuna talabi bajarilganmi (tekshirib bo‘lmasa — bloklamaymiz, bot ishlashda davom etadi)."""
    key = (chat_id, user_id)
    if time.monotonic() - _ok_cache.get(key, NEVER) < CACHE_TTL_S:
        return True
    res = await check_member(bot, chat_id, user_id)
    if res is None:
        return True
    if res:
        _ok_cache[key] = time.monotonic()
        if len(_ok_cache) > 50000:  # xotira cheksiz o‘smasin
            _ok_cache.clear()
    else:
        _ok_cache.pop(key, None)
    return res


def forget(user_id: int) -> None:
    for key in [k for k in _ok_cache if k[1] == user_id]:
        _ok_cache.pop(key, None)


async def missing_channels(bot, db: Database, user_id: int) -> list[dict]:
    """Foydalanuvchi obuna bo‘lmagan MAJBURIY kanallar."""
    channels = [c for c in await db.list_channels(only_active=True) if c["mandatory"]]
    if not channels:
        return []
    oks = await asyncio.gather(*[_is_ok(bot, c["chat_id"], user_id) for c in channels])
    return [c for c, ok in zip(channels, oks, strict=True) if not ok]


# ------------------------------------------------------------------ administrator uchun: kanalni aniqlash

def parse_channel_ref(text: str) -> str | int | None:
    """@username, t.me/username havolasi yoki -100... ID ni aniqlaydi. Yopiq havola (t.me/+xxx) — None."""
    text = (text or "").strip()
    if re.fullmatch(r"-100\d{5,}", text):
        return int(text)
    m = re.fullmatch(r"@([A-Za-z][A-Za-z0-9_]{3,})", text)
    if m:
        return f"@{m.group(1)}"
    m = re.fullmatch(r"(?:https?://)?(?:t|telegram)\.me/([A-Za-z][A-Za-z0-9_]{3,})/?", text)
    if m:
        return f"@{m.group(1)}"
    return None


async def bot_is_admin(bot, chat_id: int) -> bool:
    try:
        me = await bot.me()
        member = await bot.get_chat_member(chat_id, me.id)
    except TelegramAPIError:
        return False
    return _status(member) in ADMIN_STATUSES


async def resolve_channel(bot, ref: str | int) -> ChannelInfo:
    """Kanalni topadi va botning unda admin ekanini tekshiradi (aks holda obunani tekshirib bo‘lmaydi)."""
    try:
        chat = await bot.get_chat(ref)
    except TelegramAPIError as exc:
        raise ChannelError(
            "Kanal topilmadi. Botni kanalga administrator qilib qo‘shganingizni va "
            "@username to‘g‘riligini tekshiring."
        ) from exc
    ctype = str(getattr(getattr(chat, "type", ""), "value", getattr(chat, "type", "")))
    if ctype not in ("channel", "supergroup", "group"):
        raise ChannelError("Bu kanal yoki guruh emas.")
    if not await bot_is_admin(bot, chat.id):
        raise ChannelError(
            "Bot bu kanalda administrator emas. Kanal sozlamalaridan botni administrator qiling "
            "(obunani tekshirish uchun shu shart), so‘ng qayta yuboring."
        )
    username = getattr(chat, "username", None)
    link = None
    if not username:  # yopiq kanal: havola kerak
        try:
            link = await bot.export_chat_invite_link(chat.id)
        except TelegramAPIError:
            link = None
    return ChannelInfo(chat.id, getattr(chat, "title", None) or str(chat.id), username, link)
