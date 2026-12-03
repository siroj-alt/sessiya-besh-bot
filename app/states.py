"""Barcha FSM holatlari bir joyda."""
from aiogram.fsm.state import State, StatesGroup


class Flow(StatesGroup):
    """Referat / mustaqil ish / taqdimot / yozma ish buyurtmasi."""

    subject = State()
    topic = State()
    plan = State()
    size = State()
    size_custom = State()  # «✍️ Boshqa son» — hajmni qo‘lda yozish
    density = State()  # taqdimot: slaydlarda ma’lumot miqdori
    lang = State()
    titul = State()
    confirm = State()


class ExamFlow(StatesGroup):
    collecting = State()  # test rasmlari yig‘ilmoqda


class LectureFlow(StatesGroup):
    collecting = State()  # ma’ruza materiali yig‘ilmoqda


class AskFlow(StatesGroup):
    waiting = State()  # savol / masala kutilmoqda


class ToolFlow(StatesGroup):
    defense = State()
    quiz_topic = State()
    quiz_count = State()
    tr_wait = State()
    tr_lang = State()
    refs_wait = State()
    refs_style = State()


class AdminFlow(StatesGroup):
    add_channel = State()
    channel_link = State()
    reward = State()
    setting = State()
    broadcast = State()
    broadcast_confirm = State()
