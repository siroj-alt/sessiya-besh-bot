"""Administrator paneli: /admin — statistika, majburiy obuna kanallari, limitlar/bonuslar, ommaviy xabar."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import BaseFilter, Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import billing, subs
from .. import texts as T
from ..config import Settings
from ..db import Database
from ..keyboards import (
    admin_back_kb,
    admin_broadcast_confirm_kb,
    admin_channel_kb,
    admin_channels_back_kb,
    admin_channels_kb,
    admin_confirm_delete_kb,
    admin_home_kb,
    admin_limits_kb,
    gate_kb,
)
from ..states import AdminFlow
from .common import esc, spawn

log = logging.getLogger(__name__)
router = Router()

BROADCAST_DELAY_S = 0.05  # ~20 xabar/soniya — Telegram chegarasidan pastroq
RETRY_PAD_S = 1.0  # RetryAfter dan keyin qo‘shimcha kutish


class IsAdmin(BaseFilter):
    async def __call__(self, event, settings: Settings) -> bool:
        user = getattr(event, "from_user", None)
        return bool(user and user.id in settings.admin_ids)


router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

HOME_TEXT = (
    "🛠 <b>Admin panel</b>\n\n"
    "• Kanallar: majburiy obuna va obuna bonusi\n"
    "• Limitlar va bonuslar\n"
    "• Ommaviy xabar yuborish\n\n"
    "Buyruqlar: /give <i>user_id soni</i> — foydalanuvchiga bonus berish"
)


async def _channel_card(bot: Bot, ch: dict) -> str:
    is_admin = await subs.bot_is_admin(bot, ch["chat_id"])
    link = subs.channel_url(ch) or "yo‘q"
    return (
        f"📢 <b>{esc(ch['title'])}</b>\n"
        f"ID: <code>{ch['chat_id']}</code>\n"
        f"Havola: {esc(link)}\n"
        f"Holati: {'✅ faol' if ch['active'] else '⏸ to‘xtatilgan'}\n"
        f"Majburiy obuna: {'✅ ha' if ch['mandatory'] else '❌ yo‘q'}\n"
        f"Obuna bonusi: +{ch['reward']} buyurtma\n"
        f"Bot kanalda admin: {'✅ ha' if is_admin else '⚠️ YO‘Q — obunani tekshirib bo‘lmaydi!'}"
    )


async def _show_channel(target: Message, bot: Bot, db: Database, channel_id: int, edit: bool) -> None:
    ch = await db.get_channel(channel_id)
    if not ch:
        await target.answer("Kanal topilmadi.", reply_markup=admin_back_kb())
        return
    text = await _channel_card(bot, ch)
    if edit:
        await target.edit_text(text, reply_markup=admin_channel_kb(ch), disable_web_page_preview=True)
    else:
        await target.answer(text, reply_markup=admin_channel_kb(ch), disable_web_page_preview=True)


# ---------------------------------------------------------------- bosh sahifa

@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(HOME_TEXT, reply_markup=admin_home_kb())


@router.callback_query(F.data == "adm:home")
async def adm_home(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await cb.message.edit_text(HOME_TEXT, reply_markup=admin_home_kb())
    await cb.answer()


@router.message(Command("stats"))
@router.callback_query(F.data == "adm:stats")
async def adm_stats(event: Message | CallbackQuery, db: Database) -> None:
    s = await db.stats()
    kinds = ", ".join(f"{k}: {v}" for k, v in s["by_kind"].items()) or "—"
    text = (
        f"📊 <b>Statistika</b>\n\n"
        f"👥 Foydalanuvchilar: {s['users']} (bugun yangi: {s['new_today']})\n"
        f"🔥 Oxirgi 24 soatda faol: {s['active24']}\n"
        f"🤝 Taklif orqali kelganlar: {s['invited']}\n"
        f"✅ Bajarilgan: {kinds}\n"
        f"🕒 Oxirgi 24 soat: {s['last24']} buyurtma, xato: {s['failed24']}"
    )
    if isinstance(event, CallbackQuery):
        await event.message.edit_text(text, reply_markup=admin_back_kb())
        await event.answer()
    else:
        await event.answer(text, reply_markup=admin_back_kb())


@router.message(Command("give"))
async def cmd_give(message: Message, db: Database) -> None:
    parts = (message.text or "").split()
    if len(parts) != 3 or not parts[1].lstrip("-").isdigit() or not parts[2].lstrip("-").isdigit():
        await message.answer("Format: /give <i>user_id soni</i>\nMasalan: <code>/give 123456789 5</code>")
        return
    uid, n = int(parts[1]), int(parts[2])
    if abs(n) > 1000:
        await message.answer("Bir martada 1000 tagacha.")
        return
    if await db.add_bonus(uid, n):
        await message.answer(f"✅ {uid} ga {n:+d} bonus buyurtma berildi.")
    else:
        await message.answer("Bunday foydalanuvchi bazada yo‘q (u botga hali /start bosmagan).")


# ---------------------------------------------------------------- kanallar

@router.callback_query(F.data == "adm:ch")
async def adm_channels(cb: CallbackQuery, state: FSMContext, db: Database) -> None:
    await state.clear()
    channels = await db.list_channels()
    text = (
        "📢 <b>Kanallar</b>\n\n"
        "🔒 — majburiy obuna, 🎁 — obuna bonusi, ⏸ — to‘xtatilgan.\n"
        "Botni har bir kanalda <b>administrator</b> qilib qo‘shing — aks holda obunani tekshira olmaydi."
        + ("" if channels else "\n\nHali kanal qo‘shilmagan.")
    )
    await cb.message.edit_text(text, reply_markup=admin_channels_kb(channels))
    await cb.answer()


async def gate_report(bot: Bot, db: Database, admin_id: int) -> tuple[str, list[dict]]:
    """Majburiy obuna jonli holati: qaysi kanallar ishlaydi, qaysilari yo‘q va nima uchun."""
    channels = await db.list_channels()
    gated = [c for c in channels if c["active"] and c["mandatory"]]
    off = [c for c in channels if not (c["active"] and c["mandatory"])]
    lines = ["🩺 <b>Majburiy obuna tekshiruvi</b>", ""]
    working: list[dict] = []
    if not gated:
        lines.append(
            "❌ <b>Majburiy obuna hozir ISHLAMAYDI</b>: «🔒 majburiy» va faol kanal yo‘q.\n"
            "Kanalni oching va «🔒 Majburiy obuna» ni ✅ qiling (⏸ bo‘lsa — ▶️ Yoqish)."
        )
    for ch in gated:
        admin = await subs.bot_is_admin(bot, ch["chat_id"])
        url = subs.channel_url(ch)
        you = await subs.check_member(bot, ch["chat_id"], admin_id)
        if admin:
            working.append(ch)
        problems = []
        if not admin:
            problems.append("bot kanalda ADMIN EMAS — a’zolikni tekshira olmaydi, foydalanuvchilar to‘silmaydi")
        if not url:
            problems.append("havola yo‘q — foydalanuvchi kanalga o‘tish tugmasini ko‘rmaydi («🔗 Havolani o‘zgartirish»)")
        mark = "✅" if not problems else ("⚠️" if admin else "❌")
        lines.append(f"{mark} <b>{esc(ch['title'])}</b>")
        lines += [f"   • {p}" for p in problems] or ["   • ishlayapti: a’zo bo‘lmaganlar botdan foydalana olmaydi"]
        if you is not None:
            lines.append(f"   • siz bu kanalga {'a’zosiz' if you else 'a’zo EMASSIZ'}")
    if off:
        lines.append("")
        lines.append("Majburiy emas yoki to‘xtatilgan: " + ", ".join(esc(c["title"]) for c in off))
    lines += [
        "",
        f"Natija: {len(working)} / {len(gated)} majburiy kanal ishlayapti." if gated else "",
        "ℹ️ Siz administrator bo‘lganingiz uchun sizga obuna talabi <b>ko‘rsatilmaydi</b>. "
        "Oddiy foydalanuvchi ko‘radigan xabar namunasi pastda — haqiqiy sinov uchun boshqa (admin bo‘lmagan) "
        "akkauntdan botga yozing. Obuna bo‘lgan foydalanuvchi 2 daqiqagacha eslab qolinadi.",
    ]
    return "\n".join(x for x in lines if x is not None), working


@router.callback_query(F.data == "adm:chtest")
async def adm_channels_test(cb: CallbackQuery, state: FSMContext, bot: Bot, db: Database) -> None:
    await state.clear()
    await cb.answer("Tekshirilmoqda…")
    text, working = await gate_report(bot, db, cb.from_user.id)
    try:
        await cb.message.edit_text(text, reply_markup=admin_channels_back_kb(), disable_web_page_preview=True)
    except TelegramAPIError:  # matn o‘zgarmagan bo‘lsa Telegram xato qaytaradi
        pass
    if working:
        await cb.message.answer(
            "👁 <b>Namuna</b> — obuna bo‘lmagan foydalanuvchi shuni ko‘radi:\n\n" + T.SUB_REQUIRED,
            reply_markup=gate_kb(working),
        )


@router.callback_query(F.data == "adm:chadd")
async def adm_channel_add(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AdminFlow.add_channel)
    await cb.message.edit_text(
        "➕ <b>Kanal qo‘shish</b>\n\n"
        "1) Botni kanalga <b>administrator</b> qiling.\n"
        "2) Kanaldan istalgan xabarni shu yerga <b>forward</b> qiling, yoki kanal <code>@username</code> "
        "(yoki t.me/username havola, yoki -100… ID) ni yuboring.\n\n"
        "Bekor qilish: /cancel",
        reply_markup=admin_back_kb(),
    )
    await cb.answer()


def _forwarded_chat_id(message: Message) -> int | None:
    origin = getattr(message, "forward_origin", None)
    chat = getattr(origin, "chat", None)
    return getattr(chat, "id", None)


@router.message(AdminFlow.add_channel)
async def adm_channel_resolve(message: Message, state: FSMContext, bot: Bot, db: Database) -> None:
    ref: str | int | None = _forwarded_chat_id(message)
    if ref is None:
        ref = subs.parse_channel_ref(message.text or "")
    if ref is None:
        await message.answer(
            "Kanalni aniqlab bo‘lmadi. Kanaldan xabar forward qiling yoki @username yuboring "
            "(yopiq kanal havolasi (t.me/+…) bo‘yicha ID aniqlanmaydi — forward qiling)."
        )
        return
    try:
        info = await subs.resolve_channel(bot, ref)
    except subs.ChannelError as exc:
        await message.answer(f"⚠️ {exc}")
        return
    channel_id = await db.add_channel(info.chat_id, info.title, info.username, info.invite_link)
    if not info.username and not info.invite_link:  # yopiq kanal, havola olinmadi
        await state.set_state(AdminFlow.channel_link)
        await state.update_data(channel_id=channel_id)
        await message.answer(
            "Bu yopiq kanal — foydalanuvchilarga ko‘rsatish uchun <b>taklif havolasini</b> yuboring "
            "(masalan: https://t.me/+AbCdEf…)."
        )
        return
    await state.clear()
    await message.answer("✅ Kanal qo‘shildi.")
    await _show_channel(message, bot, db, channel_id, edit=False)


@router.callback_query(F.data.regexp(r"^adm:chl:\d+$"))
async def adm_channel_link_ask(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminFlow.channel_link)
    await state.update_data(channel_id=int(cb.data.rsplit(":", 1)[1]))
    await cb.message.answer("Yangi taklif havolasini yuboring (https://t.me/… ko‘rinishida).")
    await cb.answer()


@router.message(AdminFlow.channel_link, F.text)
async def adm_channel_link_set(message: Message, state: FSMContext, bot: Bot, db: Database) -> None:
    link = message.text.strip()
    if not link.startswith(("https://t.me/", "http://t.me/", "https://telegram.me/")):
        await message.answer("Havola https://t.me/… bilan boshlanishi kerak.")
        return
    channel_id = (await state.get_data()).get("channel_id")
    await state.clear()
    await db.update_channel(channel_id, invite_link=link)
    await _show_channel(message, bot, db, channel_id, edit=False)


@router.callback_query(F.data.regexp(r"^adm:ch:\d+$"))
async def adm_channel_open(cb: CallbackQuery, state: FSMContext, bot: Bot, db: Database) -> None:
    await state.clear()
    await _show_channel(cb.message, bot, db, int(cb.data.rsplit(":", 1)[1]), edit=True)
    await cb.answer()


@router.callback_query(F.data.regexp(r"^adm:ch[ma]:\d+$"))
async def adm_channel_toggle(cb: CallbackQuery, bot: Bot, db: Database) -> None:
    _, op, raw = cb.data.split(":")
    channel_id = int(raw)
    ch = await db.get_channel(channel_id)
    if not ch:
        await cb.answer("Kanal topilmadi", show_alert=True)
        return
    field = "mandatory" if op == "chm" else "active"
    await db.update_channel(channel_id, **{field: 0 if ch[field] else 1})
    await _show_channel(cb.message, bot, db, channel_id, edit=True)
    await cb.answer()


@router.callback_query(F.data.regexp(r"^adm:chr:\d+$"))
async def adm_channel_reward_ask(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminFlow.reward)
    await state.update_data(channel_id=int(cb.data.rsplit(":", 1)[1]))
    await cb.message.answer(
        "Bu kanalga obuna bo‘lgan foydalanuvchiga nechta <b>bonus buyurtma</b> berilsin? "
        "Raqam yuboring (0 — bonus yo‘q). Har bir foydalanuvchi bir marta oladi."
    )
    await cb.answer()


@router.message(AdminFlow.reward, F.text)
async def adm_channel_reward_set(message: Message, state: FSMContext, bot: Bot, db: Database) -> None:
    raw = message.text.strip()
    if not raw.isdigit() or int(raw) > 50:
        await message.answer("0 dan 50 gacha butun son yuboring.")
        return
    channel_id = (await state.get_data()).get("channel_id")
    await state.clear()
    await db.update_channel(channel_id, reward=int(raw))
    await _show_channel(message, bot, db, channel_id, edit=False)


@router.callback_query(F.data.regexp(r"^adm:chd:\d+$"))
async def adm_channel_delete_ask(cb: CallbackQuery) -> None:
    cid = int(cb.data.rsplit(":", 1)[1])
    await cb.message.edit_text("Kanalni ro‘yxatdan o‘chirasizmi?", reply_markup=admin_confirm_delete_kb(cid))
    await cb.answer()


@router.callback_query(F.data.regexp(r"^adm:chdy:\d+$"))
async def adm_channel_delete(cb: CallbackQuery, db: Database) -> None:
    await db.delete_channel(int(cb.data.rsplit(":", 1)[1]))
    channels = await db.list_channels()
    await cb.message.edit_text("🗑 O‘chirildi.", reply_markup=admin_channels_kb(channels))
    await cb.answer()


# ---------------------------------------------------------------- limitlar va bonuslar

@router.callback_query(F.data == "adm:lim")
async def adm_limits(cb: CallbackQuery, state: FSMContext, db: Database, settings: Settings) -> None:
    await state.clear()
    lim = await billing.get_limits(db, settings)
    lines = ["⚙️ <b>Limitlar va bonuslar</b>\n"]
    for key, label in billing.LIMIT_KEYS.items():
        lines.append(f"• {label}: <b>{getattr(lim, key)}</b>")
    lines.append("\nO‘zgartirish uchun tugmani bosing.")
    await cb.message.edit_text("\n".join(lines), reply_markup=admin_limits_kb(list(billing.LIMIT_KEYS)))
    await cb.answer()


@router.callback_query(F.data.regexp(r"^adm:set:\w+$"))
async def adm_setting_ask(cb: CallbackQuery, state: FSMContext) -> None:
    key = cb.data.split(":", 2)[2]
    if key not in billing.LIMIT_KEYS:
        await cb.answer()
        return
    await state.set_state(AdminFlow.setting)
    await state.update_data(key=key)
    await cb.message.answer(f"<b>{billing.LIMIT_KEYS[key]}</b>\nYangi qiymatni (butun son) yuboring:")
    await cb.answer()


@router.message(AdminFlow.setting, F.text)
async def adm_setting_set(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    raw = message.text.strip()
    if not raw.isdigit() or int(raw) > 1000:
        await message.answer("0 dan 1000 gacha butun son yuboring.")
        return
    key = (await state.get_data()).get("key")
    await state.clear()
    if key not in billing.LIMIT_KEYS:
        return
    await db.set_setting(key, raw)
    await message.answer(f"✅ Saqlandi: {billing.LIMIT_KEYS[key]} = {raw}", reply_markup=admin_back_kb())


# ---------------------------------------------------------------- ommaviy xabar

@router.callback_query(F.data == "adm:bc")
async def adm_broadcast_ask(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AdminFlow.broadcast)
    await cb.message.edit_text(
        "📨 <b>Ommaviy xabar</b>\n\nBarcha foydalanuvchilarga yuboriladigan xabarni yuboring "
        "(matn, rasm, video — istalgani; formatlash saqlanadi).\nBekor qilish: /cancel",
        reply_markup=admin_back_kb(),
    )
    await cb.answer()


@router.message(AdminFlow.broadcast)
async def adm_broadcast_preview(message: Message, state: FSMContext, db: Database) -> None:
    n = len(await db.all_user_ids())
    await state.update_data(bc_chat=message.chat.id, bc_msg=message.message_id)
    await state.set_state(AdminFlow.broadcast_confirm)
    await message.answer(
        f"Yuqoridagi xabar <b>{n}</b> ta foydalanuvchiga yuboriladi. Tasdiqlaysizmi?",
        reply_markup=admin_broadcast_confirm_kb(),
    )


@router.callback_query(AdminFlow.broadcast_confirm, F.data == "adm:bcgo")
async def adm_broadcast_go(cb: CallbackQuery, state: FSMContext, bot: Bot, db: Database) -> None:
    data = await state.get_data()
    await state.clear()
    await cb.answer()
    await cb.message.edit_text("📨 Yuborish boshlandi…")
    spawn(_broadcast(bot, db, cb.message.chat.id, data["bc_chat"], data["bc_msg"]))


async def _broadcast(bot: Bot, db: Database, report_chat: int, src_chat: int, src_msg: int) -> None:
    sent = blocked = failed = 0
    for uid in await db.all_user_ids():
        for attempt in (1, 2):
            try:
                await bot.copy_message(uid, src_chat, src_msg)
                sent += 1
            except TelegramRetryAfter as exc:
                if attempt == 1:
                    await asyncio.sleep(exc.retry_after + RETRY_PAD_S)
                    continue
                failed += 1
            except TelegramForbiddenError:
                blocked += 1  # foydalanuvchi botni bloklagan
            except TelegramAPIError:
                failed += 1
            break
        await asyncio.sleep(BROADCAST_DELAY_S)
    try:
        await bot.send_message(
            report_chat, f"📨 Yuborish tugadi.\n✅ Yetkazildi: {sent}\n🚫 Bloklagan: {blocked}\n⚠️ Xato: {failed}"
        )
    except TelegramAPIError:
        pass
