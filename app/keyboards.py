from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from . import texts as T
from .generators.presentation import THEMES

SIZES = {
    "referat": [8, 12, 16, 20],
    "mustaqil": [6, 10, 15, 20],
    "taqdimot": [10, 12, 15, 20],
    "yozma": [2, 4, 6],
}
# «✍️ Boshqa son» bilan qo‘lda kiritish chegaralari (min, max)
SIZE_RANGE = {
    "referat": (5, 30),
    "mustaqil": (5, 30),
    "taqdimot": (6, 30),
    "yozma": (1, 10),
}


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=T.BTN_REFERAT), KeyboardButton(text=T.BTN_MUSTAQIL)],
            [KeyboardButton(text=T.BTN_TAQDIMOT), KeyboardButton(text=T.BTN_EXAM)],
            [KeyboardButton(text=T.BTN_LECTURE), KeyboardButton(text=T.BTN_ASK)],
            [KeyboardButton(text=T.BTN_TOOLS), KeyboardButton(text=T.BTN_WORKS)],
            [KeyboardButton(text=T.BTN_BONUS), KeyboardButton(text=T.BTN_PROFILE)],
        ],
        resize_keyboard=True,
    )


def size_kb(kind: str) -> InlineKeyboardMarkup:
    unit = "slayd" if kind == "taqdimot" else "bet"
    btns = [InlineKeyboardButton(text=f"{n} {unit}", callback_data=f"size:{n}") for n in SIZES[kind]]
    rows = [btns[i : i + 2] for i in range(0, len(btns), 2)]
    rows.append([InlineKeyboardButton(text=T.BTN_CUSTOM_SIZE, callback_data="size:custom")])
    rows.append([InlineKeyboardButton(text=T.BTN_CANCEL, callback_data="cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def density_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=name, callback_data=f"dens:{code}") for code, name in T.DENSITY_NAMES.items()],
            [InlineKeyboardButton(text=T.BTN_CANCEL, callback_data="cancel")],
        ]
    )


def lang_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=name, callback_data=f"lang:{code}") for code, name in T.LANG_NAMES.items()],
            [InlineKeyboardButton(text=T.BTN_CANCEL, callback_data="cancel")],
        ]
    )


def skip_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=T.BTN_SKIP, callback_data="titul:skip")],
            [InlineKeyboardButton(text=T.BTN_CANCEL, callback_data="cancel")],
        ]
    )


def confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=T.BTN_GO, callback_data="go"),
                InlineKeyboardButton(text=T.BTN_CANCEL, callback_data="cancel"),
            ]
        ]
    )


def exam_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🧪 Test — rasm yuboraman", callback_data="exam:test")],
            [InlineKeyboardButton(text="📝 Yozma ish", callback_data="exam:written")],
        ]
    )


def test_go_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Javoblarni chiqarish", callback_data="test:go")],
            [InlineKeyboardButton(text=T.BTN_CANCEL, callback_data="cancel")],
        ]
    )


def plan_skip_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Reja yo‘q — o‘zing tuz", callback_data="plan:skip")],
            [InlineKeyboardButton(text=T.BTN_CANCEL, callback_data="cancel")],
        ]
    )


def _kb(rows: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def cancel_row() -> list[InlineKeyboardButton]:
    return [_btn(T.BTN_CANCEL, "cancel")]


def bonus_hint_kb() -> InlineKeyboardMarkup:
    return _kb([[_btn(T.BTN_GET_BONUS, "go:bonus")]])


# ------------------------------------------------------------ obuna va bonus

def gate_kb(channels: list[dict]) -> InlineKeyboardMarkup:
    from .subs import channel_url

    rows = []
    for ch in channels:
        url = channel_url(ch)
        if url:
            rows.append([InlineKeyboardButton(text=f"📢 {ch['title'][:40]}", url=url)])
    rows.append([_btn(T.BTN_SUB_CHECK, "sub:check")])
    return _kb(rows)


def bonus_kb(share_url: str, unclaimed: list[dict]) -> InlineKeyboardMarkup:
    from .subs import channel_url

    rows = [[InlineKeyboardButton(text=T.BTN_SHARE, url=share_url)]]
    for ch in unclaimed:
        url = channel_url(ch)
        if url:
            rows.append([InlineKeyboardButton(text=f"📢 {ch['title'][:32]} (+{ch['reward']})", url=url)])
    if unclaimed:
        rows.append([_btn(T.BTN_CLAIM, "bonus:claim")])
    return _kb(rows)


# ------------------------------------------------------------ ma’ruza va asboblar

def lecture_kb() -> InlineKeyboardMarkup:
    return _kb(
        [
            [_btn("📒 Konspekt", "lec:notes"), _btn("📌 Shpargalka", "lec:cheat")],
            [_btn("❓ Savol-javob", "lec:qa"), _btn("🧩 Quiz", "lec:quiz")],
            cancel_row(),
        ]
    )


def tools_kb() -> InlineKeyboardMarkup:
    return _kb(
        [
            [_btn("🛡 Himoya savollari", "tool:defense")],
            [_btn("🧩 Quiz (mavzu bo‘yicha)", "tool:quiz")],
            [_btn("🌐 Tarjima", "tool:translate")],
            [_btn("📎 Adabiyotlar formati", "tool:refs")],
        ]
    )


def lang_pick_kb(prefix: str) -> InlineKeyboardMarkup:
    return _kb(
        [[_btn(name, f"{prefix}:{code}") for code, name in T.LANG_NAMES.items()], cancel_row()]
    )


def refs_style_kb() -> InlineKeyboardMarkup:
    return _kb([[_btn(name, f"refs:{key}") for key, name in T.REFS_STYLE_NAMES.items()], cancel_row()])


def quiz_count_kb() -> InlineKeyboardMarkup:
    return _kb([[_btn(f"{n} ta", f"qz:{n}") for n in (5, 10, 15)], cancel_row()])


# ------------------------------------------------------------ tayyor ishdan keyin

def result_kb(kind: str, order_id: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if kind == "taqdimot":
        names = list(THEMES.items())
        rows.append([_btn(th.name, f"theme:{key}:{order_id}") for key, th in names[:3]])
        rows.append([_btn(th.name, f"theme:{key}:{order_id}") for key, th in names[3:]])
    else:
        rows.append(
            [
                _btn(T.BTN_SHORTER, f"edit:short:{order_id}"),
                _btn(T.BTN_LONGER, f"edit:long:{order_id}"),
                _btn(T.BTN_SIMPLER, f"edit:simple:{order_id}"),
            ]
        )
    rows.append([_btn(T.BTN_DEFENSE, f"def:{order_id}")])
    return _kb(rows)


def works_kb(works: list[dict], when) -> InlineKeyboardMarkup:
    rows = []
    for w in works:
        icon = T.WORK_KIND_ICONS.get(w["kind"], "📄")
        title = w["topic"][:34] + ("…" if len(w["topic"]) > 34 else "")
        rows.append([_btn(f"{icon} {title} · {when(w['created_at'])}", f"work:{w['id']}")])
    return _kb(rows)


# ------------------------------------------------------------ administrator

def admin_home_kb() -> InlineKeyboardMarkup:
    return _kb(
        [
            [_btn("📊 Statistika", "adm:stats"), _btn("📢 Kanallar", "adm:ch")],
            [_btn("⚙️ Limitlar va bonuslar", "adm:lim"), _btn("📨 Xabar yuborish", "adm:bc")],
        ]
    )


def admin_back_kb() -> InlineKeyboardMarkup:
    return _kb([[_btn("⬅️ Admin panel", "adm:home")]])


def admin_channels_kb(channels: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for ch in channels:
        flags = ("🔒" if ch["mandatory"] else "") + (f"🎁+{ch['reward']}" if ch["reward"] else "") + ("" if ch["active"] else "⏸")
        rows.append([_btn(f"📢 {ch['title'][:30]} {flags}".strip(), f"adm:ch:{ch['id']}")])
    rows.append([_btn("➕ Kanal qo‘shish", "adm:chadd")])
    if channels:
        rows.append([_btn("🩺 Majburiy obunani tekshirish", "adm:chtest")])
    rows.append([_btn("⬅️ Admin panel", "adm:home")])
    return _kb(rows)


def admin_channel_kb(ch: dict) -> InlineKeyboardMarkup:
    cid = ch["id"]
    return _kb(
        [
            [_btn(f"🔒 Majburiy obuna: {'✅ yoqilgan' if ch['mandatory'] else '❌ o‘chiq'}", f"adm:chm:{cid}")],
            [_btn(f"🎁 Obuna bonusi: +{ch['reward']}", f"adm:chr:{cid}")],
            [_btn(f"{'⏸ To‘xtatish' if ch['active'] else '▶️ Yoqish'}", f"adm:cha:{cid}")],
            [_btn("🔗 Havolani o‘zgartirish", f"adm:chl:{cid}"), _btn("🗑 O‘chirish", f"adm:chd:{cid}")],
            [_btn("⬅️ Kanallar", "adm:ch")],
        ]
    )


def admin_confirm_delete_kb(cid: int) -> InlineKeyboardMarkup:
    return _kb([[_btn("🗑 Ha, o‘chirish", f"adm:chdy:{cid}"), _btn("Yo‘q", f"adm:ch:{cid}")]])


def admin_limits_kb(keys: list[str]) -> InlineKeyboardMarkup:
    rows = [[_btn(f"✏️ {k}", f"adm:set:{k}")] for k in keys]
    rows.append([_btn("⬅️ Admin panel", "adm:home")])
    return _kb(rows)


def admin_broadcast_confirm_kb() -> InlineKeyboardMarkup:
    return _kb([[_btn("✅ Yuborish", "adm:bcgo"), _btn(T.BTN_CANCEL, "adm:home")]])


def cancel_only_kb() -> InlineKeyboardMarkup:
    return _kb([cancel_row()])


def admin_channels_back_kb() -> InlineKeyboardMarkup:
    return _kb([[_btn("🔄 Qayta tekshirish", "adm:chtest")], [_btn("⬅️ Kanallar", "adm:ch")]])
