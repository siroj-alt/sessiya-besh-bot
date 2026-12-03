"""Handlerlar mantig‘ini SOXTA aiogram bilan boshidan oxirigacha sinaydi (haqiqiy aiogram/tarmoq shart emas).

Bu aiogram API sini emas, bizning oqim mantig‘imizni tekshiradi: holatlar, limit, fon vazifasi, xato holatlari."""
import asyncio
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))


# ------------------------------------------------------------------ soxta aiogram
class _Any:
    def __init__(self, *a, **kw):
        self.args, self.kw = a, kw

    def __getattr__(self, name):
        return _Any()

    def __call__(self, *a, **kw):
        return _Any()

    def __and__(self, o): return self
    def __or__(self, o): return self
    def __invert__(self): return self
    def __eq__(self, o): return True
    __hash__ = object.__hash__


class _State:
    def __set_name__(self, owner, name):
        self.name = f"{owner.__name__}:{name}"

    def __repr__(self):
        return self.name


class _StatesGroup:
    pass


class _Router:
    def _deco(self, *a, **kw):
        return lambda fn: fn

    message = callback_query = error = _deco


def _install_stubs():
    def mod(name, **attrs):
        m = types.ModuleType(name)
        m.__dict__.update(attrs)
        sys.modules[name] = m
        return m

    mod("aiogram", Bot=object, F=_Any(), Router=_Router)
    mod("aiogram.exceptions", TelegramAPIError=type("TelegramAPIError", (Exception,), {}))
    mod("aiogram.filters", Command=_Any, CommandStart=_Any, StateFilter=_Any)
    mod("aiogram.fsm", )
    mod("aiogram.fsm.context", FSMContext=object)
    mod("aiogram.fsm.state", State=_State, StatesGroup=_StatesGroup)
    mod("aiogram.types", CallbackQuery=object, ErrorEvent=object, Message=object, User=object,
        FSInputFile=lambda path, filename=None: ("FILE", str(path), filename),
        InlineKeyboardButton=_Any, InlineKeyboardMarkup=_Any, KeyboardButton=_Any, ReplyKeyboardMarkup=_Any)


_install_stubs()

from app import handlers as H  # noqa: E402
from app import texts as T  # noqa: E402
from app.ai import AIBusy  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db import Database  # noqa: E402
from fake_ai import FakeAI  # noqa: E402


# ------------------------------------------------------------------ soxta Telegram obyektlari
class FSM:
    def __init__(self):
        self.state, self.data = None, {}

    async def clear(self): self.state, self.data = None, {}
    async def set_state(self, s): self.state = s
    async def get_data(self): return dict(self.data)
    async def update_data(self, **kw): self.data.update(kw)


class FakeBot:
    def __init__(self):
        self.sent, self.docs, self.edits, self.deleted = [], [], [], []

    async def send_message(self, chat_id, text, **kw): self.sent.append(text)
    async def send_document(self, chat_id, file, caption=None, **kw): self.docs.append((file, caption))
    async def edit_message_text(self, text, chat_id=None, message_id=None, **kw): self.edits.append(text)
    async def delete_message(self, chat_id, message_id): self.deleted.append(message_id)
    async def download(self, file_id, destination=None, **kw): destination.write(b"\xff\xd8jpeg")


class Msg:
    _n = 0

    def __init__(self, user, text=None, photo=None, caption=None, log=None):
        Msg._n += 1
        self.from_user, self.text, self.photo, self.caption = user, text, photo, caption
        self.chat = types.SimpleNamespace(id=user.id)
        self.message_id = Msg._n
        self.log = log if log is not None else []

    async def answer(self, text, **kw):
        self.log.append(text)
        return Msg(self.from_user, log=self.log)

    async def edit_text(self, text, **kw):
        self.log.append(text)


class CB:
    def __init__(self, user, data, message):
        self.from_user, self.data, self.message = user, data, message
        self.alerts = []

    async def answer(self, text=None, show_alert=False, **kw):
        if text:
            self.alerts.append(text)


def user(uid=1):
    return types.SimpleNamespace(id=uid, username=f"u{uid}", full_name=f"User {uid}")


async def drain():
    while H._tasks:
        await asyncio.gather(*list(H._tasks))


def mk_settings(tmp, limit=3):
    return Settings("t", "gemini", "k", "m", frozenset({999}), limit, 3, Path(tmp) / "db.sqlite3", Path(tmp) / "out")


async def run_doc_flow(kind, fsm, db, ai, bot, st, u, log, topic="Sun’iy intellekt"):
    m = lambda text: Msg(u, text, log=log)  # noqa: E731
    await H.pick_kind(Msg(u, {"referat": T.BTN_REFERAT, "mustaqil": T.BTN_MUSTAQIL, "taqdimot": T.BTN_TAQDIMOT}[kind], log=log), fsm, db, st)
    if fsm.state is not H.Flow.subject:
        return False
    await H.got_subject(m("Pedagogika"), fsm)
    await H.got_topic(m(topic), fsm)
    anchor = Msg(u, log=log)
    await H.got_size(CB(u, f"size:{ {'referat': 8, 'mustaqil': 10, 'taqdimot': 12}[kind] }", anchor), fsm)
    await H.got_lang(CB(u, "lang:uz", anchor), fsm, bot, db, ai, st)
    await H.got_titul(m("TATU\nDI-21\nSiroj\nProf. Aliyev"), fsm)
    assert fsm.state is H.Flow.confirm, fsm.state
    await H.go(CB(u, "go", anchor), fsm, bot, db, ai, st)
    await drain()
    return True


async def main():
    tmp = tempfile.mkdtemp()
    st = mk_settings(tmp)
    db = Database(st.db_path)
    bot, ai, u, log = FakeBot(), FakeAI(), user(1), []
    fsm = FSM()

    # A) referat, mustaqil, taqdimot — to‘liq oqim
    for kind, ext in (("referat", ".docx"), ("mustaqil", ".docx"), ("taqdimot", ".pptx")):
        assert await run_doc_flow(kind, fsm, db, ai, bot, st, u, log), kind
        (f, caption) = bot.docs[-1]
        assert f[2].endswith(ext), f
        assert not __import__("os").path.exists(f[1]), "vaqtinchalik fayl o‘chirilmagan"
        assert u.id not in H.ACTIVE
    assert len(bot.docs) == 3

    # D) limit: 3 ta bajarildi -> 4-si rad etiladi
    log.clear()
    ok = await run_doc_flow("referat", fsm, db, ai, bot, st, u, log)
    assert not ok and T.LIMIT_REACHED in log, log
    assert await db.count_today(1) == 3

    # B) yozma ish (admin limitsiz): reja bilan va rejasiz
    adm, log2, fsm2 = user(999), [], FSM()
    cbq = lambda d, a: CB(adm, d, a)  # noqa: E731
    for plan_text in ("1. Birinchi qonun\n2. Ikkinchi qonun\n3. Uchinchi qonun", None):
        await fsm2.clear()
        anchor = Msg(adm, log=log2)
        await H.exam_written_start(cbq("exam:written", anchor), fsm2, db, st)
        assert fsm2.state is H.Flow.subject
        await H.got_subject(Msg(adm, "Fizika", log=log2), fsm2)
        await H.got_topic(Msg(adm, "Nyuton qonunlari", log=log2), fsm2)
        assert fsm2.state is H.Flow.plan
        if plan_text:
            await H.got_plan(Msg(adm, plan_text, log=log2), fsm2)
            assert fsm2.data["plan"] == ["Birinchi qonun", "Ikkinchi qonun", "Uchinchi qonun"]
        else:
            await H.skip_plan(cbq("plan:skip", anchor), fsm2)
            assert fsm2.data["plan"] == []
        await H.got_size(cbq("size:2", anchor), fsm2)
        await H.got_lang(cbq("lang:uz", anchor), fsm2, bot, db, ai, st)
        assert fsm2.state is H.Flow.confirm and "Yozma ish" in log2[-1], log2[-1]
        await H.go(cbq("go", anchor), fsm2, bot, db, ai, st)
        await drain()
        assert bot.docs[-1][0][2].startswith("yozma_ish_") and bot.docs[-1][1] == T.DONE_CAPTION_WRITTEN

    # C) test: ikkita rasm + matn -> javoblar
    log3, fsm3 = [], FSM()
    anchor = Msg(adm, log=log3)
    await H.exam_test_start(cbq("exam:test", anchor), fsm3, db, st)
    assert fsm3.state is H.ExamFlow.collecting
    # bo‘sh yuborishga urinish
    c = cbq("test:go", anchor)
    await H.test_go(c, fsm3, bot, db, ai, st)
    assert c.alerts == [T.EXAM_NEED_CONTENT]
    photo = lambda fid: [types.SimpleNamespace(file_id="small"), types.SimpleNamespace(file_id=fid)]  # noqa: E731
    await asyncio.gather(
        H.test_collect(Msg(adm, photo=photo("a"), caption="1-sahifa", log=log3), fsm3),
        H.test_collect(Msg(adm, photo=photo("b"), log=log3), fsm3),
        H.test_collect(Msg(adm, text="3) Qo‘shimcha savol", log=log3), fsm3),
    )
    assert fsm3.data["file_ids"] == ["a", "b"] and len(fsm3.data["texts"]) == 2, fsm3.data
    for i in range(10):  # 6 tadan oshmasin
        await H.test_collect(Msg(adm, photo=photo(f"x{i}"), log=log3), fsm3)
    assert len(fsm3.data["file_ids"]) == H.MAX_TEST_PHOTOS
    await H.test_go(cbq("test:go", anchor), fsm3, bot, db, ai, st)
    assert any(x.startswith("Javoblar:") and "<work>" not in x for x in log3), log3
    assert T.EXAM_TEST_FOOTER in log3 and fsm3.state is None and adm.id not in H.ACTIVE

    # E) AI band: buyurtma muvaffaqiyatsiz, limit sarflanmaydi, foydalanuvchiga aniq xabar
    class BusyAI(FakeAI):
        async def structured(self, *a, **k): raise AIBusy("429")
        async def text(self, *a, **k): raise AIBusy("429")

    u2, log4, fsm4, bot2 = user(2), [], FSM(), FakeBot()
    await run_doc_flow("referat", fsm4, db, BusyAI(), bot2, st, u2, log4)
    assert bot2.docs == [] and T.FAILED_BUSY in bot2.edits, bot2.edits
    assert await db.count_today(2) == 0 and u2.id not in H.ACTIVE
    # test rejimida ham
    log5, fsm5 = [], FSM()
    a2 = Msg(u2, log=log5)
    await H.exam_test_start(CB(u2, "exam:test", a2), fsm5, db, st)
    await H.test_collect(Msg(u2, text="1) savol", log=log5), fsm5)
    await H.test_go(CB(u2, "test:go", a2), fsm5, bot2, db, BusyAI(), st)
    assert T.FAILED_BUSY in log5 and await db.count_today(2) == 0

    # F) bir vaqtda ikkinchi buyurtma
    H.ACTIVE.add(3)
    log6, fsm6 = [], FSM()
    await H.pick_kind(Msg(user(3), T.BTN_REFERAT, log=log6), fsm6, db, st)
    assert log6 == [T.BUSY]
    H.ACTIVE.discard(3)

    # G) _chunks
    assert H._chunks("x" * 3900) == ["x" * 3900] and H._chunks("") == []

    s = await db.stats()
    print("flow testlari OK:", s)


asyncio.run(main())
