from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from . import texts as T

SIZES = {
    "referat": [8, 12, 16, 20],
    "mustaqil": [6, 10, 15, 20],
    "taqdimot": [10, 12, 15, 20],
    "yozma": [2, 4, 6],
}


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=T.BTN_REFERAT), KeyboardButton(text=T.BTN_MUSTAQIL)],
            [KeyboardButton(text=T.BTN_TAQDIMOT), KeyboardButton(text=T.BTN_EXAM)],
            [KeyboardButton(text=T.BTN_PROFILE)],
        ],
        resize_keyboard=True,
    )


def size_kb(kind: str) -> InlineKeyboardMarkup:
    unit = "slayd" if kind == "taqdimot" else "bet"
    btns = [InlineKeyboardButton(text=f"{n} {unit}", callback_data=f"size:{n}") for n in SIZES[kind]]
    rows = [btns[i : i + 2] for i in range(0, len(btns), 2)]
    rows.append([InlineKeyboardButton(text=T.BTN_CANCEL, callback_data="cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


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
