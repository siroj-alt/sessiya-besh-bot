"""Bot mantig‘ini SOXTA aiogram bilan boshidan oxirigacha sinaydi (haqiqiy aiogram/tarmoq shart emas).

Bu aiogram API sini emas, bizning mantiqni tekshiradi: holatlar, limit/bonus, referal, majburiy obuna (middleware),
admin panel, fon vazifalari, xato holatlari."""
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


class _Reg:
    def __call__(self, *a, **kw):
        return lambda fn: fn

    def filter(self, *a, **kw): ...
    def outer_middleware(self, *a, **kw): ...


class _Router:
    def __init__(self, *a, **kw):
        self.message, self.callback_query, self.error = _Reg(), _Reg(), _Reg()


class TelegramAPIError(Exception): ...
class TelegramForbiddenError(TelegramAPIError): ...
class TelegramRetryAfter(TelegramAPIError):
    retry_after = 0


class Message: ...
class CallbackQuery: ...


def _install_stubs():
    def mod(name, **attrs):
        m = types.ModuleType(name)
        m.__dict__.update(attrs)
        sys.modules[name] = m
        return m

    mod("aiogram", Bot=object, F=_Any(), Router=_Router, BaseMiddleware=object)
    mod("aiogram.exceptions", TelegramAPIError=TelegramAPIError, TelegramForbiddenError=TelegramForbiddenError,
        TelegramRetryAfter=TelegramRetryAfter)
    mod("aiogram.filters", Command=_Any, CommandStart=_Any, StateFilter=_Any, BaseFilter=object)
    mod("aiogram.fsm")
    mod("aiogram.fsm.context", FSMContext=object)
    mod("aiogram.fsm.state", State=_State, StatesGroup=_StatesGroup)
    mod("aiogram.types", CallbackQuery=CallbackQuery, ErrorEvent=object, Message=Message, User=object,
        FSInputFile=lambda path, filename=None: ("FILE", str(path), filename),
        InlineKeyboardButton=_Any, InlineKeyboardMarkup=_Any, KeyboardButton=_Any, ReplyKeyboardMarkup=_Any)


_install_stubs()

from app import billing, subs  # noqa: E402
from app import texts as T  # noqa: E402
from app.ai import AIBusy, AIUnsupported  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db import Database  # noqa: E402
from app.handlers import admin as A  # noqa: E402
from app.handlers import common as C  # noqa: E402
from app.handlers import extras as E  # noqa: E402
from app.handlers import menu as M  # noqa: E402
from app.handlers import orders as O  # noqa: E402
from app.handlers import results as R  # noqa: E402
from app.middlewares import GateMiddleware  # noqa: E402
from app.states import AdminFlow, AskFlow, ExamFlow, Flow, LectureFlow, ToolFlow  # noqa: E402
from fake_ai import FakeAI  # noqa: E402

E.POLL_DELAY_S = 0
A.BROADCAST_DELAY_S = 0
A.RETRY_PAD_S = 0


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
        self.sent, self.docs, self.edits, self.deleted, self.polls, self.copied = [], [], [], [], [], []
        self.members = {}  # (chat_id, user_id) -> status
        self.unreachable = set()  # get_chat_member xato beradigan kanallar
        self.bot_admin_in = set()
        self.chats = {}  # ref -> chat
        self.blocked = set()
        self.retry_once = set()
        self.export_ok = True
        self.downloads = []

    async def me(self): return types.SimpleNamespace(id=1000, username="testbot")
    async def send_message(self, chat_id, text, **kw): self.sent.append((chat_id, text, kw))
    async def send_document(self, chat_id, file, caption=None, **kw): self.docs.append((file, caption, kw))
    async def edit_message_text(self, text, chat_id=None, message_id=None, **kw): self.edits.append(text)
    async def delete_message(self, chat_id, message_id): self.deleted.append(message_id)
    async def send_poll(self, chat_id, **kw): self.polls.append(kw)

    async def download(self, file_id, destination=None, **kw):
        self.downloads.append(file_id)
        destination.write(b"\xff\xd8jpeg")

    async def get_chat_member(self, chat_id, user_id):
        if chat_id in self.unreachable:
            raise TelegramAPIError("bot admin emas")
        if user_id == 1000:
            return types.SimpleNamespace(status="administrator" if chat_id in self.bot_admin_in else "member")
        return types.SimpleNamespace(status=self.members.get((chat_id, user_id), "left"))

    async def get_chat(self, ref):
        if ref not in self.chats:
            raise TelegramAPIError("chat not found")
        return self.chats[ref]

    async def export_chat_invite_link(self, chat_id):
        if not self.export_ok:
            raise TelegramAPIError("no rights")
        return f"https://t.me/+invite{abs(chat_id)}"

    async def copy_message(self, chat_id, from_chat_id, message_id):
        if chat_id in self.retry_once:
            self.retry_once.discard(chat_id)
            raise TelegramRetryAfter()
        if chat_id in self.blocked:
            raise TelegramForbiddenError("blocked")
        self.copied.append(chat_id)

    def texts_to(self, chat_id):
        return [t for c, t, _ in self.sent if c == chat_id]


class Msg(Message):
    _n = 0

    def __init__(self, user, text=None, photo=None, caption=None, document=None, voice=None, audio=None,
                 forward_origin=None, log=None):
        Msg._n += 1
        self.from_user, self.text, self.photo, self.caption = user, text, photo, caption
        self.document, self.voice, self.audio, self.forward_origin = document, voice, audio, forward_origin
        self.chat = types.SimpleNamespace(id=user.id)
        self.message_id = Msg._n
        self.log = log if log is not None else []
        self.markups, self.docs_sent = [], []

    async def answer(self, text, **kw):
        self.log.append(text)
        self.markups.append(kw.get("reply_markup"))
        return Msg(self.from_user, log=self.log)

    async def answer_document(self, file, caption=None, **kw):
        self.docs_sent.append((file, caption))
        self.log.append(f"[DOC] {caption}")

    async def edit_text(self, text, **kw):
        self.log.append(text)

    async def delete(self): self.log.append("[DELETED]")


class CB(CallbackQuery):
    def __init__(self, user, data, message):
        self.from_user, self.data, self.message = user, data, message
        self.alerts, self.answered = [], 0

    async def answer(self, text=None, show_alert=False, **kw):
        self.answered += 1
        if text:
            self.alerts.append(text)


def user(uid=1, name=None):
    return types.SimpleNamespace(id=uid, username=f"u{uid}", full_name=name or f"User {uid}", is_bot=False)


def photo(fid):
    return [types.SimpleNamespace(file_id="small"), types.SimpleNamespace(file_id=fid)]


def datas(markup):
    """Klaviaturadagi barcha callback_data va url larni ro‘yxat qiladi."""
    out = []
    for row in markup.kw.get("inline_keyboard", []):
        for b in row:
            out.append(b.kw.get("callback_data") or b.kw.get("url"))
    return out


async def drain():
    while C._tasks:
        await asyncio.gather(*list(C._tasks))


def mk_settings(tmp, limit=3, light=15):
    return Settings("t", "gemini", "k", "m", (), frozenset({999}), limit, light, 2, 1, 3,
                    Path(tmp) / "db.sqlite3", Path(tmp) / "out")


class Env:
    def __init__(self, tmp, limit=3, light=15):
        self.st = mk_settings(tmp, limit, light)
        self.db = Database(self.st.db_path)
        self.bot, self.ai = FakeBot(), FakeAI()
        self.fsms: dict[int, FSM] = {}

    def fsm(self, uid):
        return self.fsms.setdefault(uid, FSM())

    async def new_user(self, uid, **kw):
        await self.db.upsert_user(uid, f"u{uid}", f"User {uid}", **kw)
        return user(uid)

    async def doc_flow(self, kind, u, log, ai=None, topic="Sun’iy intellekt", size=None, density="mid"):
        fsm = self.fsm(u.id)
        m = lambda text: Msg(u, text, log=log)  # noqa: E731
        await M.btn_kind(m({"referat": T.BTN_REFERAT, "mustaqil": T.BTN_MUSTAQIL, "taqdimot": T.BTN_TAQDIMOT}[kind]),
                         fsm, self.db, self.st)
        if fsm.state is not Flow.subject:
            return False
        await O.got_subject(m("Pedagogika"), fsm)
        await O.got_topic(m(topic), fsm)
        anchor = Msg(u, log=log)
        if size is None:
            await O.got_size(CB(u, f"size:{ {'referat': 8, 'mustaqil': 10, 'taqdimot': 12}[kind] }", anchor), fsm)
        else:  # «✍️ Boshqa son» orqali qo‘lda
            await O.got_size(CB(u, "size:custom", anchor), fsm)
            assert fsm.state is Flow.size_custom
            await O.got_size_custom(m(size), fsm)
        if kind == "taqdimot":
            assert fsm.state is Flow.density, fsm.state
            await O.got_density(CB(u, f"dens:{density}", anchor), fsm)
        await O.got_lang(CB(u, "lang:uz", anchor), fsm)
        await O.got_titul(m("TATU\nDI-21\nSiroj\nProf. Aliyev"), fsm)
        assert fsm.state is Flow.confirm, fsm.state
        await O.go(CB(u, "go", anchor), fsm, self.bot, self.db, ai or self.ai, self.st)
        await drain()
        return True


async def last_order_id(db, uid):
    works = await db.list_works(uid, 1)
    return works[0]["id"]


# ================================================================== testlar
async def t_documents(env: Env):
    u, log = await env.new_user(1), []
    for kind, ext in (("referat", ".docx"), ("mustaqil", ".docx"), ("taqdimot", ".pptx")):
        assert await env.doc_flow(kind, u, log), kind
        f, caption, kw = env.bot.docs[-1]
        assert f[2].endswith(ext), f
        assert not Path(f[1]).exists(), "vaqtinchalik fayl o‘chirilmagan"
        assert u.id not in C.ACTIVE
        buttons = datas(kw["reply_markup"])
        oid = await last_order_id(env.db, 1)
        if kind == "taqdimot":
            assert f"theme:green:{oid}" in buttons and f"def:{oid}" in buttons
        else:
            assert {f"edit:short:{oid}", f"edit:long:{oid}", f"edit:simple:{oid}", f"def:{oid}"} <= set(buttons)
    assert len(env.bot.docs) == 3
    assert len(await env.db.list_works(1)) == 3

    # 4-buyurtma: limit tugadi, bonus yo‘q -> rad etiladi (bonus tugmasi bilan)
    log.clear()
    assert not await env.doc_flow("referat", u, log)
    assert T.LIMIT_REACHED in log
    # bonus berilsa — davom etadi, kunlik hisobga kirmaydi
    await env.db.add_bonus(1, 1)
    assert await env.doc_flow("referat", u, log)
    assert (await env.db.quota(1, 3, 15))["bonus"] == 0
    log.clear()
    assert not await env.doc_flow("referat", u, log)

    # AI band: buyurtma bajarilmaydi, limit va bonus sarflanmaydi
    class BusyAI(FakeAI):
        async def structured(self, *a, **k): raise AIBusy("429")
        async def text(self, *a, **k): raise AIBusy("429")

    u2, log2, bot2 = await env.new_user(2), [], env.bot
    await env.db.add_bonus(2, 0)
    n_edits = len(bot2.edits)
    await env.doc_flow("referat", u2, log2, ai=BusyAI())
    assert bot2.edits[n_edits:] and bot2.edits[-1] == T.FAILED_BUSY, bot2.edits[-3:]
    assert (await env.db.quota(2, 3, 15))["daily_left"] == 3 and u2.id not in C.ACTIVE
    assert await env.db.list_works(2) == []

    # bir vaqtda ikkinchi buyurtma
    C.ACTIVE.add(3)
    u3, log3 = user(3), []
    await M.btn_kind(Msg(u3, T.BTN_REFERAT, log=log3), FSM(), env.db, env.st)
    assert log3 == [T.BUSY]
    C.ACTIVE.discard(3)


async def t_custom_size(env: Env):
    """«✍️ Boshqa son» bilan hajm, taqdimotda ma’lumot miqdori, noto‘g‘ri sonlar."""
    u, log = await env.new_user(999), []  # admin: limit yo‘q
    assert await env.doc_flow("taqdimot", u, log, size="18 ta slayd", density="high")
    oid = await last_order_id(env.db, 999)
    order = await env.db.get_order(oid)
    assert order["payload"]["data"]["size"] == 18 and order["payload"]["data"]["density"] == "high"
    assert len(order["payload"]["content"]["slides"]) == 15  # 18 - titul - reja - rahmat
    assert "5-7 bullets" in env.ai.last_deck_prompt
    assert any("Ma’lumot: 🔶 Ko‘p" in x for x in log), log

    log.clear()
    assert await env.doc_flow("taqdimot", u, log, density="low")
    assert "2-3 bullets" in env.ai.last_deck_prompt
    log.clear()
    assert await env.doc_flow("referat", u, log, size="25")
    order = await env.db.get_order(await last_order_id(env.db, 999))
    assert order["payload"]["data"]["size"] == 25 and "density" not in order["payload"]["data"]

    # noto‘g‘ri qiymatlar: holat o‘zgarmaydi, ogohlantiriladi
    fsm, log = env.fsm(5), []
    u5 = await env.new_user(5)
    await M.btn_kind(Msg(u5, T.BTN_TAQDIMOT, log=log), fsm, env.db, env.st)
    await O.got_subject(Msg(u5, "Fizika", log=log), fsm)
    await O.got_topic(Msg(u5, "Optika", log=log), fsm)
    anchor = Msg(u5, log=log)
    await O.got_size(CB(u5, "size:custom", anchor), fsm)
    for bad in ("3", "31", "ko‘p", "100500"):
        log.clear()
        await O.got_size_custom(Msg(u5, bad, log=log), fsm)
        assert fsm.state is Flow.size_custom and log and "6 dan 30 gacha" in log[0], (bad, log)
    await O.got_size_custom(Msg(u5, "6", log=log), fsm)
    assert fsm.state is Flow.density
    await O.got_density(CB(u5, "dens:hack", anchor), fsm)  # noma’lum qiymat
    assert fsm.state is Flow.density
    assert O.parse_size("  12-bet") == 12 and O.parse_size("1234") is None and O.parse_size("yo‘q") is None


async def t_written_and_test(env: Env):
    adm, log2, fsm2 = user(999), [], FSM()
    await env.db.upsert_user(999, "adm", "Admin")
    cbq = lambda d, a: CB(adm, d, a)  # noqa: E731
    for plan_text in ("1. Birinchi qonun\n2. Ikkinchi qonun\n3. Uchinchi qonun", None):
        await fsm2.clear()
        anchor = Msg(adm, log=log2)
        await O.exam_written_start(cbq("exam:written", anchor), fsm2, env.db, env.st)
        assert fsm2.state is Flow.subject
        await O.got_subject(Msg(adm, "Fizika", log=log2), fsm2)
        await O.got_topic(Msg(adm, "Nyuton qonunlari", log=log2), fsm2)
        assert fsm2.state is Flow.plan
        if plan_text:
            await O.got_plan(Msg(adm, plan_text, log=log2), fsm2)
            assert fsm2.data["plan"] == ["Birinchi qonun", "Ikkinchi qonun", "Uchinchi qonun"]
        else:
            await O.skip_plan(cbq("plan:skip", anchor), fsm2)
            assert fsm2.data["plan"] == []
        await O.got_size(cbq("size:2", anchor), fsm2)
        await O.got_lang(cbq("lang:uz", anchor), fsm2)
        assert fsm2.state is Flow.confirm and "Yozma ish" in log2[-1], log2[-1]
        await O.go(cbq("go", anchor), fsm2, env.bot, env.db, env.ai, env.st)
        await drain()
        f, caption, _ = env.bot.docs[-1]
        assert f[2].startswith("yozma_ish_") and caption == T.DONE_CAPTION_WRITTEN

    # test: ikkita rasm + matn -> javoblar (yengil amal)
    log3, fsm3 = [], FSM()
    anchor = Msg(adm, log=log3)
    await O.exam_test_start(cbq("exam:test", anchor), fsm3, env.db, env.st)
    assert fsm3.state is ExamFlow.collecting
    c = cbq("test:go", anchor)
    await O.test_go(c, fsm3, env.bot, env.db, env.ai, env.st)
    assert c.alerts == [T.EXAM_NEED_CONTENT]
    await asyncio.gather(
        O.test_collect(Msg(adm, photo=photo("a"), caption="1-sahifa", log=log3), fsm3),
        O.test_collect(Msg(adm, photo=photo("b"), log=log3), fsm3),
        O.test_collect(Msg(adm, text="3) Qo‘shimcha savol", log=log3), fsm3),
    )
    assert fsm3.data["file_ids"] == ["a", "b"] and len(fsm3.data["texts"]) == 2, fsm3.data
    for i in range(10):
        await O.test_collect(Msg(adm, photo=photo(f"x{i}"), log=log3), fsm3)
    assert len(fsm3.data["file_ids"]) == O.MAX_TEST_PHOTOS
    await O.test_go(cbq("test:go", anchor), fsm3, env.bot, env.db, env.ai, env.st)
    assert any(x.startswith("Javoblar:") and "<work>" not in x for x in log3), log3
    assert T.EXAM_TEST_FOOTER in log3 and fsm3.state is None and adm.id not in C.ACTIVE

    # AI band: test xatosi — holat saqlanadi (qayta urinish mumkin), limit qaytariladi
    class BusyAI(FakeAI):
        async def text(self, *a, **k): raise AIBusy("429")

    u2, log5, fsm5 = await env.new_user(22), [], FSM()
    a2 = Msg(u2, log=log5)
    await O.exam_test_start(CB(u2, "exam:test", a2), fsm5, env.db, env.st)
    await O.test_collect(Msg(u2, text="1) savol", log=log5), fsm5)
    before = await env.db.quota(22, 3, 15)
    await O.test_go(CB(u2, "test:go", a2), fsm5, env.bot, env.db, BusyAI(), env.st)
    assert T.FAILED_BUSY in log5 and (await env.db.quota(22, 3, 15))["light_left"] == before["light_left"]
    assert fsm5.state is ExamFlow.collecting, "xatodan keyin qayta urinish mumkin bo‘lishi kerak"


async def t_referral_and_bonus(env: Env):
    # taklif qiluvchi
    inviter = await env.new_user(50)
    # /start ref_50 orqali kelgan yangi foydalanuvchi — middleware ref ni yozadi va do‘stga +1 beradi
    gate = GateMiddleware()
    called = []

    async def handler(event, data):
        called.append(event)
        return "ok"

    data = {"db": env.db, "settings": env.st, "bot": env.bot}
    friend = user(51)
    ev = Msg(friend, "/start ref_50")
    assert await gate(handler, ev, data) == "ok"
    fu = await env.db.get_user(51)
    assert fu["ref_by"] == 50 and fu["bonus"] == 1
    assert T.REF_WELCOME.format(n=1) in env.bot.texts_to(51)
    # xuddi shu foydalanuvchi qayta /start ref_999 bossa — o‘zgarmaydi
    await gate(handler, Msg(friend, "/start ref_52"), data)
    assert (await env.db.get_user(51))["ref_by"] == 50 and (await env.db.get_user(51))["bonus"] == 1
    # o‘zini o‘zi taklif qilish va bazada yo‘q referrer
    await gate(handler, Msg(user(53), "/start ref_53"), data)
    await gate(handler, Msg(user(54), "/start ref_424242"), data)
    assert (await env.db.get_user(53))["ref_by"] is None and (await env.db.get_user(54))["ref_by"] is None

    # do‘st birinchi ishini oladi -> taklif qiluvchiga bonus + xabar
    log = []
    assert await env.doc_flow("referat", friend, log)
    assert (await env.db.get_user(50))["bonus"] == 2
    assert T.REF_NEW_FRIEND.format(n=2) in env.bot.texts_to(50)
    # ikkinchi ish — bonus takrorlanmaydi
    await env.doc_flow("mustaqil", friend, log)
    assert (await env.db.get_user(50))["bonus"] == 2

    # bonus ekrani: havola va kanallar
    ch = await env.db.add_channel(-100500, "Bonus kanal", "bonuskanal", None, mandatory=False, reward=2)
    log2 = []
    await M.show_bonus(Msg(inviter, log=log2), env.bot, env.db, env.st, 50)
    assert "https://t.me/testbot?start=ref_50" in log2[0] and "Bonus kanal" not in log2[0]
    assert T.BONUS_CHANNELS.strip().split("\n")[-1] in log2[0]
    # kanalga a’zo bo‘lmasa — bonus yo‘q
    cbc = CB(inviter, "bonus:claim", Msg(inviter, log=log2))
    await M.cb_claim(cbc, env.bot, env.db)
    assert cbc.alerts == [T.BONUS_NONE] and (await env.db.get_user(50))["bonus"] == 2
    env.bot.members[(-100500, 50)] = "member"
    cbc = CB(inviter, "bonus:claim", Msg(inviter, log=log2))
    await M.cb_claim(cbc, env.bot, env.db)
    assert (await env.db.get_user(50))["bonus"] == 4 and T.BONUS_CLAIMED.format(n=2, bonus=4) in log2
    cbc = CB(inviter, "bonus:claim", Msg(inviter, log=log2))
    await M.cb_claim(cbc, env.bot, env.db)
    assert cbc.alerts == [T.BONUS_NONE], "bonus faqat bir marta"
    await env.db.delete_channel(ch)

    # profil
    log3 = []
    await M.btn_profile(Msg(inviter, T.BTN_PROFILE, log=log3), FSM(), env.db, env.st)
    assert "Bonus buyurtmalar: 4" in log3[0] and "Taklif qilgan do‘stlar: 1" in log3[0]


async def t_gate(env: Env):
    subs._ok_cache.clear()
    gate = GateMiddleware()
    called = []

    async def handler(event, data):
        called.append(event)
        return "ok"

    data = {"db": env.db, "settings": env.st, "bot": env.bot}
    cid = await env.db.add_channel(-100111, "Majburiy", "majburiy", None, mandatory=True)
    ch2 = await env.db.add_channel(-100222, "Yopiq", None, "https://t.me/+abc", mandatory=True)
    u = user(60)

    # a’zo emas -> bloklanadi, obuna xabari (tugmalar bilan)
    ev = Msg(u, T.BTN_REFERAT)
    assert await gate(handler, ev, data) is None and called == []
    chat_id, text, kw = env.bot.sent[-1]
    assert chat_id == 60 and T.SUB_REQUIRED in text
    btns = datas(kw["reply_markup"])
    assert "https://t.me/majburiy" in btns and "https://t.me/+abc" in btns and "sub:check" in btns

    # server endigina ishga tushgan (monotonic soat ~0): baribir bloklanadi (avval 2 daqiqa hamma o‘tib ketardi)
    real_mono = subs.time.monotonic
    subs.time.monotonic = lambda: 5.0
    try:
        subs._ok_cache.clear()
        assert await gate(handler, Msg(u, "x"), data) is None and called == []
    finally:
        subs.time.monotonic = real_mono

    # bitta kanalga a’zo bo‘ldi — yana bloklanadi
    env.bot.members[(-100111, 60)] = "member"
    assert await gate(handler, Msg(u, "x"), data) is None
    # ikkinchisiga ham -> o‘tadi
    env.bot.members[(-100222, 60)] = "administrator"
    assert await gate(handler, Msg(u, "x"), data) == "ok" and len(called) == 1
    # keshdan: a’zolikdan chiqsa ham CACHE_TTL ichida o‘tadi, kesh tozalangach bloklanadi
    env.bot.members[(-100111, 60)] = "left"
    assert await gate(handler, Msg(u, "x"), data) == "ok"
    subs.forget(60)
    assert await gate(handler, Msg(u, "x"), data) is None

    # callback bloklanadi: answer() chaqiriladi va xabar chatga yuboriladi
    cbq = CB(u, "size:8", Msg(u))
    n = len(env.bot.sent)
    assert await gate(handler, cbq, data) is None and cbq.answered == 1 and len(env.bot.sent) == n + 1
    # sub:check callback har doim o‘tadi
    assert await gate(handler, CB(u, "sub:check", Msg(u)), data) == "ok"

    # obunani tekshirish tugmasi
    cbc = CB(u, "sub:check", Msg(u))
    await M.sub_check(cbc, env.bot, env.db)
    assert cbc.alerts == [T.SUB_NOT_YET]
    env.bot.members[(-100111, 60)] = "restricted"  # restricted + is_member yo‘q -> a’zo emas
    cbc = CB(u, "sub:check", Msg(u))
    await M.sub_check(cbc, env.bot, env.db)
    assert cbc.alerts == [T.SUB_NOT_YET]
    env.bot.members[(-100111, 60)] = "member"
    logm = []
    cbc = CB(u, "sub:check", Msg(u, log=logm))
    await M.sub_check(cbc, env.bot, env.db)
    assert cbc.alerts == [T.SUB_OK] and T.WELCOME in logm

    # administrator va botlar tekshirilmaydi
    assert await gate(handler, Msg(user(999), "x"), data) == "ok"
    # bot kanalda admin emas (tekshirib bo‘lmaydi) -> bloklamaymiz
    subs.forget(61)
    env.bot.unreachable = {-100111, -100222}
    assert await gate(handler, Msg(user(61), "x"), data) == "ok"
    env.bot.unreachable = set()
    # to‘xtatilgan yoki majburiy bo‘lmagan kanal bloklamaydi
    await env.db.update_channel(cid, mandatory=0)
    await env.db.update_channel(ch2, active=0)
    subs.forget(62)
    assert await gate(handler, Msg(user(62), "x"), data) == "ok"
    # --- admin uchun jonli tekshiruv (🩺): kanal majburiy emas -> «ishlamaydi»
    text, working = await A.gate_report(env.bot, env.db, 999)
    assert "ISHLAMAYDI" in text and working == [], text
    # majburiy, lekin bot admin emas -> ❌ va sababi
    await env.db.update_channel(cid, mandatory=1)
    text, working = await A.gate_report(env.bot, env.db, 999)
    assert "ADMIN EMAS" in text and "0 / 1" in text and working == [], text
    # bot admin -> ishlayapti; namuna xabar tugmalari bilan yuboriladi
    env.bot.bot_admin_in.add(-100111)
    logt = []
    cbt = CB(user(999), "adm:chtest", Msg(user(999), log=logt))
    await A.adm_channels_test(cbt, env.fsm(999), env.bot, env.db)
    joined = "\n".join(map(str, logt))
    assert "1 / 1" in joined and "ishlayapti" in joined and T.SUB_REQUIRED in joined, logt
    # havolasi yo‘q kanal -> ogohlantirish
    await env.db.update_channel(ch2, active=1)
    await env.db.update_channel(ch2, invite_link=None)
    env.bot.bot_admin_in.add(-100222)
    text, working = await A.gate_report(env.bot, env.db, 999)
    assert "havola yo‘q" in text and len(working) == 2, text
    env.bot.bot_admin_in.clear()
    await env.db.delete_channel(cid)
    await env.db.delete_channel(ch2)


async def t_recovery(env: Env):
    """Deploy/qayta ishga tushish: chala buyurtma yopiladi, limit band qolmaydi, bonus qaytadi, egasiga xabar."""
    from app.recovery import recover_orphans

    await env.new_user(80)
    await env.db.add_bonus(80, 1)
    limits = await billing.get_limits(env.db, env.st)
    # kunlik limitni to‘ldiramiz: oxirgisi «running» holida qoladi (jarayon o‘ldirilgan)
    ids = []
    for i in range(limits.daily_limit):
        ids.append(await billing.reserve(env.db, env.st, 80, "referat", f"Mavzu {i}"))
    for oid in ids[:-1]:
        await env.db.complete_order(oid, None, 0)
    stuck = ids[-1]
    await env.db.set_order_message(stuck, 80, 555)
    bonus_order = await billing.reserve(env.db, env.st, 80, "referat", "SQL turlari")  # bonus hisobidan
    assert bonus_order and (await env.db.get_user(80))["bonus"] == 0
    await env.db.set_order_message(bonus_order, 80, 556)
    light = await billing.reserve(env.db, env.st, 80, "konspekt", "x" * 200)  # xabar manzili hali yo‘q

    env.bot.edits.clear()
    sent_before = len(env.bot.sent)
    n = await recover_orphans(env.bot, env.db, "bot qayta ishga tushdi")
    assert n == 3, n
    for oid in (stuck, bonus_order, light):
        assert (await env.db.get_order(oid))["status"] == "failed"
    assert (await env.db.get_user(80))["bonus"] == 1  # bonus qaytdi
    assert env.bot.edits.count(T.STOPPED_MARK) == 2  # osilgan «tayyorlanmoqda…» xabarlari yangilandi
    msgs = [t for c, t, _ in env.bot.sent[sent_before:] if c == 80]
    assert len(msgs) == 3 and "«SQL turlari»" in msgs[1] and "…»" in msgs[2], msgs
    # limit band qolmadi: yana buyurtma bera oladi (bonussiz, kunlik limitdan)
    again = await billing.reserve(env.db, env.st, 80, "referat", "Yana")
    assert again is not None and (await env.db.get_user(80))["bonus"] == 1
    await env.db.complete_order(again, None, 0)
    assert await recover_orphans(env.bot, env.db, "yana") == 0  # ikkinchi marta hech narsa qilmaydi

    # «go» bosilganda xabar manzili bazaga yoziladi
    log = []
    assert await env.doc_flow("referat", await env.new_user(81), log)
    order = await env.db.get_order(await last_order_id(env.db, 81))
    assert order["chat_id"] == 81 and order["msg_id"] is not None


async def t_results(env: Env):
    u, other = await env.new_user(70), await env.new_user(71)
    log = []
    await env.doc_flow("referat", u, log)
    await env.doc_flow("taqdimot", u, log)
    works = await env.db.list_works(70)
    assert [w["kind"] for w in works] == ["taqdimot", "referat"]
    deck_id, doc_id = works[0]["id"], works[1]["id"]
    anchor = Msg(u, log=log)

    # qisqartirish: yangi fayl, mazmun yangilandi, yengil limit sarflandi
    before = (await env.db.get_order(doc_id))["payload"]["content"]
    n_docs = len(env.bot.docs)
    await R.edit_work(CB(u, f"edit:short:{doc_id}", anchor), env.bot, env.db, env.ai, env.st)
    assert len(env.bot.docs) == n_docs + 1 and env.bot.docs[-1][1] == T.EDIT_CAPTION
    after = (await env.db.get_order(doc_id))["payload"]["content"]
    assert len(after["intro"]) < len(before["intro"]) and after["chapters"][0]["heading"] == before["chapters"][0]["heading"]
    assert (await env.db.quota(70, 3, 15))["light_used"] == 1
    # taqdimotni matn bo‘yicha tahrirlab bo‘lmaydi
    c = CB(u, f"edit:short:{deck_id}", anchor)
    await R.edit_work(c, env.bot, env.db, env.ai, env.st)
    assert c.alerts == [T.EDIT_UNSUPPORTED]
    # begona foydalanuvchi, mavjud bo‘lmagan ish, noto‘g‘ri rejim
    c = CB(other, f"edit:short:{doc_id}", anchor)
    await R.edit_work(c, env.bot, env.db, env.ai, env.st)
    assert c.alerts == [T.NOT_YOURS]
    c = CB(u, "edit:short:99999", anchor)
    await R.edit_work(c, env.bot, env.db, env.ai, env.st)
    assert c.alerts == [T.ORDER_GONE]
    n_docs = len(env.bot.docs)
    await R.edit_work(CB(u, f"edit:bogus:{doc_id}", anchor), env.bot, env.db, env.ai, env.st)
    await R.edit_work(CB(u, "edit:short:abc", anchor), env.bot, env.db, env.ai, env.st)
    assert len(env.bot.docs) == n_docs

    # edit AI xatosi: eski mazmun saqlanadi, limit qaytariladi
    class BusyAI(FakeAI):
        async def text(self, *a, **k): raise AIBusy("429")

    used = (await env.db.quota(70, 3, 15))["light_used"]
    await R.edit_work(CB(u, f"edit:long:{doc_id}", anchor), env.bot, env.db, BusyAI(), env.st)
    assert (await env.db.get_order(doc_id))["payload"]["content"] == after
    assert (await env.db.quota(70, 3, 15))["light_used"] == used and T.FAILED_BUSY in log

    # taqdimot dizayni (AI ishlatilmaydi, limit sarflanmaydi)
    calls = len(env.ai.calls)
    used = (await env.db.quota(70, 3, 15))["light_used"]
    n_docs = len(env.bot.docs)
    await R.change_theme(CB(u, f"theme:red:{deck_id}", anchor), env.bot, env.db, env.st)
    assert len(env.bot.docs) == n_docs + 1 and env.bot.docs[-1][0][2].endswith(".pptx")
    assert (await env.db.get_order(deck_id))["payload"]["data"]["theme"] == "red"
    assert len(env.ai.calls) == calls and (await env.db.quota(70, 3, 15))["light_used"] == used
    c = CB(u, f"theme:green:{doc_id}", anchor)  # hujjatga dizayn qo‘llanmaydi
    await R.change_theme(c, env.bot, env.db, env.st)
    assert len(env.bot.docs) == n_docs + 1
    await R.change_theme(CB(u, f"theme:nope:{deck_id}", anchor), env.bot, env.db, env.st)

    # himoya savollari
    log.clear()
    await R.defense_for_work(CB(u, f"def:{doc_id}", anchor), env.bot, env.db, env.ai, env.st)
    assert any("Javob:" in x for x in log) and log[0] != "" and T.DEFENSE_FOOTER in log
    c = CB(other, f"def:{doc_id}", anchor)
    await R.defense_for_work(c, env.bot, env.db, env.ai, env.st)
    assert c.alerts == [T.NOT_YOURS]

    # mening ishlarim
    log.clear()
    await R.show_works(Msg(u, log=log), env.db, 70)
    assert log == [T.WORKS_TITLE]
    log.clear()
    await R.show_works(Msg(other, log=log), env.db, 71)
    assert log == [T.WORKS_EMPTY]
    n_docs = len(env.bot.docs)
    await R.resend_work(CB(u, f"work:{doc_id}", anchor), env.bot, env.db, env.st)
    f, caption, kw = env.bot.docs[-1]
    assert len(env.bot.docs) == n_docs + 1 and caption == T.WORK_SENT and f[2].endswith(".docx")
    c = CB(other, f"work:{doc_id}", anchor)
    await R.resend_work(c, env.bot, env.db, env.st)
    assert c.alerts == [T.NOT_YOURS]


async def t_extras(env: Env):
    u = await env.new_user(80)
    fsm, log = FSM(), []

    # ---- ma’ruzadan
    await E.begin_lecture(Msg(u, log=log), fsm)
    assert fsm.state is LectureFlow.collecting
    c = CB(u, "lec:notes", Msg(u, log=log))
    await E.lecture_action(c, fsm, env.bot, env.db, env.ai, env.st)
    assert c.alerts == [T.LECTURE_NEED]
    await E.lecture_text(Msg(u, "Fotosintez — yorug‘lik energiyasi kimyoviy energiyaga aylanadi. " * 5, log=log), fsm)
    await E.lecture_photo(Msg(u, photo=photo("p1"), caption="izoh", log=log), fsm)
    assert fsm.data["file_ids"] == ["p1"] and "izoh" in fsm.data["text"]

    class FakeDoc:
        file_size = 1000
        file_id = "d1"
        file_name = "mazmun.txt"

    await E.lecture_document(Msg(u, document=FakeDoc(), log=log), fsm, env.bot)  # download -> "\xff\xd8jpeg" (txt sifatida)
    assert any("Qabul qilindi" in x for x in log)
    FakeDoc.file_name = "virus.exe"
    log.clear()
    await E.lecture_document(Msg(u, document=FakeDoc(), log=log), fsm, env.bot)
    assert log == [T.FILE_BAD_TYPE]
    FakeDoc.file_size = 99 * 1024 * 1024
    FakeDoc.file_name = "a.pdf"
    log.clear()
    await E.lecture_document(Msg(u, document=FakeDoc(), log=log), fsm, env.bot)
    assert log == [T.FILE_TOO_BIG]
    for i in range(6):
        await E.lecture_photo(Msg(u, photo=photo(f"q{i}"), log=log), fsm)
    assert len(fsm.data["file_ids"]) == E.MAX_LECTURE_PHOTOS

    for action, expect in (("lec:notes", "Konspekt"), ("lec:cheat", "Shpargalka")):
        anchor = Msg(u, log=log)
        await E.lecture_action(CB(u, action, anchor), fsm, env.bot, env.db, env.ai, env.st)
        assert expect.lower() in anchor.docs_sent[-1][1].lower(), anchor.docs_sent
        assert anchor.docs_sent[-1][0][2].endswith(".docx") and not Path(anchor.docs_sent[-1][0][1]).exists()
    log.clear()
    await E.lecture_action(CB(u, "lec:qa", Msg(u, log=log)), fsm, env.bot, env.db, env.ai, env.st)
    assert any(x.startswith(T.QA_HEADER) and "12. Savol 12?" in x for x in log)
    await E.lecture_action(CB(u, "lec:quiz", Msg(u, log=log)), fsm, env.bot, env.db, env.ai, env.st)
    assert len(env.bot.polls) == 10 and fsm.state is LectureFlow.collecting
    p = env.bot.polls[0]
    assert p["type"] == "quiz" and p["is_anonymous"] is False and p["options"][p["correct_option_id"]] == "To‘g‘ri javob"
    assert env.bot.downloads.count("p1") >= 4, "rasmlar AI ga yuborilishi kerak"
    assert u.id not in C.ACTIVE

    # ---- savol / masala
    fsm2, log2 = FSM(), []
    await E.begin_ask(Msg(u, log=log2), fsm2)
    assert fsm2.state is AskFlow.waiting
    await E.ask_question(Msg(u, "2+2 nechchi?", log=log2), fsm2, env.bot, env.db, env.ai, env.st)
    assert "Javob: 4" in log2[-1] and "(audio)" not in log2[-1]
    await E.ask_question(Msg(u, photo=photo("m1"), log=log2), fsm2, env.bot, env.db, env.ai, env.st)
    voice = types.SimpleNamespace(file_id="v1")
    await E.ask_question(Msg(u, voice=voice, log=log2), fsm2, env.bot, env.db, env.ai, env.st)
    assert "(audio)" in log2[-1]

    class NoAudioAI(FakeAI):
        async def text(self, system, user_, max_tokens, images=None):
            if images and images[0][1].startswith("audio/"):
                raise AIUnsupported("audio")
            return await super().text(system, user_, max_tokens, images)

    used = (await env.db.quota(80, 3, 15))["light_used"]
    await E.ask_question(Msg(u, voice=voice, log=log2), fsm2, env.bot, env.db, NoAudioAI(), env.st)
    assert log2[-1] == T.FAILED_UNSUPPORTED and (await env.db.quota(80, 3, 15))["light_used"] == used

    # ---- asboblar
    log3 = []
    await E.show_tools(Msg(u, log=log3), fsm2)
    assert log3 == [T.TOOLS_MENU] and fsm2.state is None
    # himoya
    await E.tool_defense(CB(u, "tool:defense", Msg(u, log=log3)), fsm2)
    assert fsm2.state is ToolFlow.defense
    await E.defense_topic(Msg(u, "AI", log=log3), fsm2, env.bot, env.db, env.ai, env.st)  # juda qisqa? (3 dan kam)
    assert log3[-1] == T.TOO_SHORT and fsm2.state is ToolFlow.defense
    await E.defense_topic(Msg(u, "Pedagogika — Sun’iy intellekt", log=log3), fsm2, env.bot, env.db, env.ai, env.st)
    assert any(x.startswith(T.DEFENSE_HEADER) for x in log3) and fsm2.state is None
    # quiz (mavzu bo‘yicha)
    env.bot.polls.clear()
    await E.tool_quiz(CB(u, "tool:quiz", Msg(u, log=log3)), fsm2)
    await E.quiz_topic(Msg(u, "Fotosintez", log=log3), fsm2)
    assert fsm2.state is ToolFlow.quiz_count
    c = CB(u, "qz:7", Msg(u, log=log3))
    await E.quiz_go(c, fsm2, env.bot, env.db, env.ai, env.st)
    assert len(env.bot.polls) == 0 and fsm2.state is ToolFlow.quiz_count, "7 ruxsat etilmagan"
    await E.quiz_go(CB(u, "qz:5", Msg(u, log=log3)), fsm2, env.bot, env.db, env.ai, env.st)
    assert len(env.bot.polls) == 5 and fsm2.state is None
    # tarjima: qisqa matn -> xabar, uzun matn -> fayl
    await E.tool_translate(CB(u, "tool:translate", Msg(u, log=log3)), fsm2)
    await E.translate_text_msg(Msg(u, "Salom dunyo", log=log3), fsm2)
    assert fsm2.state is ToolFlow.tr_lang
    await E.translate_go(CB(u, "trl:ru", Msg(u, log=log3)), fsm2, env.bot, env.db, env.ai, env.st)
    assert any(x.startswith("[TARJIMA] Salom") for x in log3) and fsm2.state is None
    await E.tool_translate(CB(u, "tool:translate", Msg(u, log=log3)), fsm2)
    await E.translate_text_msg(Msg(u, ("Uzun gap. " * 200 + "\n\n") * 5, log=log3), fsm2)
    anchor = Msg(u, log=log3)
    await E.translate_go(CB(u, "trl:en", anchor), fsm2, env.bot, env.db, env.ai, env.st)
    assert anchor.docs_sent and anchor.docs_sent[-1][0][2] == "tarjima_en.docx"
    # adabiyotlar
    await E.tool_refs(CB(u, "tool:refs", Msg(u, log=log3)), fsm2)
    await E.refs_text(Msg(u, "qisqa", log=log3), fsm2)
    assert log3[-1] == T.TOO_SHORT
    await E.refs_text(Msg(u, "Karimov A. Pedagogika. 2020\nLex.uz qonun matni", log=log3), fsm2)
    await E.refs_go(CB(u, "refs:apa", Msg(u, log=log3)), fsm2, env.bot, env.db, env.ai, env.st)
    assert any(x.startswith("📎 Adabiyotlar (APA 7)") and x.count("[formatlangan]") == 2 for x in log3)

    # yengil limit tugagach: rad etiladi (bonus tugmasisiz)
    u9 = await env.new_user(81)
    st_small = mk_settings(tempfile.mkdtemp(), light=1)
    st_small = Settings(**{**st_small.__dict__, "db_path": env.st.db_path, "out_dir": env.st.out_dir})
    log4 = []
    await E.ask_question(Msg(u9, "birinchi", log=log4), FSM(), env.bot, env.db, env.ai, st_small)
    await E.ask_question(Msg(u9, "ikkinchi", log=log4), FSM(), env.bot, env.db, env.ai, st_small)
    assert log4[-1] == T.LIGHT_LIMIT_REACHED


async def t_admin(env: Env):
    # filtr
    f = A.IsAdmin()
    assert await f(Msg(user(999)), env.st) and not await f(Msg(user(5)), env.st)

    adm = user(999)
    fsm, log = FSM(), []
    await env.db.upsert_user(999, "adm", "Admin")
    await A.cmd_admin(Msg(adm, "/admin", log=log), fsm)
    assert log == [A.HOME_TEXT]

    # kanal qo‘shish: avval bot admin emas
    env.bot.chats[-100900] = types.SimpleNamespace(id=-100900, title="Yangi kanal", username="yangi", type="channel")
    env.bot.chats["@yangi"] = env.bot.chats[-100900]
    await A.adm_channel_add(CB(adm, "adm:chadd", Msg(adm, log=log)), fsm)
    assert fsm.state is AdminFlow.add_channel
    await A.adm_channel_resolve(Msg(adm, "bu kanal emas", log=log), fsm, env.bot, env.db)
    assert "aniqlab bo‘lmadi" in log[-1]
    await A.adm_channel_resolve(Msg(adm, "@yoq_kanal", log=log), fsm, env.bot, env.db)
    assert "Kanal topilmadi" in log[-1]
    await A.adm_channel_resolve(Msg(adm, "@yangi", log=log), fsm, env.bot, env.db)
    assert "administrator emas" in log[-1] and await env.db.list_channels() == []
    # forward qilingan xabar orqali, bot admin
    env.bot.bot_admin_in.add(-100900)
    fwd = types.SimpleNamespace(chat=types.SimpleNamespace(id=-100900))
    await A.adm_channel_resolve(Msg(adm, forward_origin=fwd, log=log), fsm, env.bot, env.db)
    chans = await env.db.list_channels()
    assert len(chans) == 1 and chans[0]["username"] == "yangi" and chans[0]["mandatory"] == 1 and fsm.state is None
    assert any("YO‘Q" not in x and "Yangi kanal" in x for x in log)
    cid = chans[0]["id"]

    # yopiq kanal: havola olinmadi -> admin havola yuboradi
    env.bot.chats[-100901] = types.SimpleNamespace(id=-100901, title="Yopiq", username=None, type="supergroup")
    env.bot.bot_admin_in.add(-100901)
    env.bot.export_ok = False
    await A.adm_channel_add(CB(adm, "adm:chadd", Msg(adm, log=log)), fsm)
    await A.adm_channel_resolve(Msg(adm, "-1001234567", log=log), fsm, env.bot, env.db)  # topilmaydi
    env.bot.chats[-1001234567] = env.bot.chats[-100901]
    await A.adm_channel_resolve(Msg(adm, "-1001234567", log=log), fsm, env.bot, env.db)
    assert fsm.state is AdminFlow.channel_link
    await A.adm_channel_link_set(Msg(adm, "noto‘g‘ri", log=log), fsm, env.bot, env.db)
    assert fsm.state is AdminFlow.channel_link
    await A.adm_channel_link_set(Msg(adm, "https://t.me/+qwerty", log=log), fsm, env.bot, env.db)
    priv = [c for c in await env.db.list_channels() if c["chat_id"] == -100901][0]
    assert priv["invite_link"] == "https://t.me/+qwerty" and subs.channel_url(priv) == "https://t.me/+qwerty"
    env.bot.export_ok = True

    # majburiy / faol / bonus
    await A.adm_channel_toggle(CB(adm, f"adm:chm:{cid}", Msg(adm, log=log)), env.bot, env.db)
    assert (await env.db.get_channel(cid))["mandatory"] == 0
    await A.adm_channel_toggle(CB(adm, f"adm:chm:{cid}", Msg(adm, log=log)), env.bot, env.db)
    assert (await env.db.get_channel(cid))["mandatory"] == 1
    await A.adm_channel_toggle(CB(adm, f"adm:cha:{cid}", Msg(adm, log=log)), env.bot, env.db)
    assert (await env.db.get_channel(cid))["active"] == 0
    await A.adm_channel_reward_ask(CB(adm, f"adm:chr:{cid}", Msg(adm, log=log)), fsm)
    assert fsm.state is AdminFlow.reward
    await A.adm_channel_reward_set(Msg(adm, "abc", log=log), fsm, env.bot, env.db)
    assert fsm.state is AdminFlow.reward
    await A.adm_channel_reward_set(Msg(adm, "3", log=log), fsm, env.bot, env.db)
    assert (await env.db.get_channel(cid))["reward"] == 3 and fsm.state is None
    c = CB(adm, "adm:cha:99999", Msg(adm, log=log))
    await A.adm_channel_toggle(c, env.bot, env.db)
    assert c.alerts == ["Kanal topilmadi"]
    # majburiy kanal sifatida middleware ishlashi (admin boshqargan kanal)
    await A.adm_channel_toggle(CB(adm, f"adm:cha:{cid}", Msg(adm, log=log)), env.bot, env.db)  # qayta faol
    subs._ok_cache.clear()
    assert [m["id"] for m in await subs.missing_channels(env.bot, env.db, 777)] == [cid, priv["id"]]
    # o‘chirish
    await A.adm_channel_delete(CB(adm, f"adm:chdy:{cid}", Msg(adm, log=log)), env.db)
    await A.adm_channel_delete(CB(adm, f"adm:chdy:{priv['id']}", Msg(adm, log=log)), env.db)
    assert await env.db.list_channels() == []

    # limitlar
    await A.adm_limits(CB(adm, "adm:lim", Msg(adm, log=log)), fsm, env.db, env.st)
    assert "Kunlik asosiy limit" in log[-1]
    await A.adm_setting_ask(CB(adm, "adm:set:daily_limit", Msg(adm, log=log)), fsm)
    await A.adm_setting_set(Msg(adm, "-5", log=log), fsm, env.db, env.st)
    assert fsm.state is AdminFlow.setting
    await A.adm_setting_set(Msg(adm, "7", log=log), fsm, env.db, env.st)
    assert (await billing.get_limits(env.db, env.st)).daily_limit == 7 and fsm.state is None
    await env.db.set_setting("daily_limit", "3")
    c = CB(adm, "adm:set:hack", Msg(adm, log=log))
    await A.adm_setting_ask(c, fsm)
    assert fsm.state is None

    # /give
    await env.new_user(90)
    await env.new_user(91)
    await A.cmd_give(Msg(adm, "/give 90 5", log=log), env.db)
    assert (await env.db.get_user(90))["bonus"] == 5 and "+5" in log[-1]
    await A.cmd_give(Msg(adm, "/give 12345 5", log=log), env.db)
    assert "yo‘q" in log[-1]
    await A.cmd_give(Msg(adm, "/give x", log=log), env.db)
    assert log[-1].startswith("Format")
    await A.cmd_give(Msg(adm, "/give 90 99999", log=log), env.db)
    assert "1000" in log[-1] and (await env.db.get_user(90))["bonus"] == 5

    # statistika
    await A.adm_stats(Msg(adm, "/stats", log=log), env.db)
    assert "Foydalanuvchilar" in log[-1]

    # ommaviy xabar: bloklagan va RetryAfter holatlari
    total = len(await env.db.all_user_ids())
    env.bot.blocked = {90}
    env.bot.retry_once = {91}
    await A.adm_broadcast_ask(CB(adm, "adm:bc", Msg(adm, log=log)), fsm)
    assert fsm.state is AdminFlow.broadcast
    await A.adm_broadcast_preview(Msg(adm, "E’lon matni", log=log), fsm, env.db)
    assert fsm.state is AdminFlow.broadcast_confirm and f"<b>{total}</b>" in log[-1]
    await A.adm_broadcast_go(CB(adm, "adm:bcgo", Msg(adm, log=log)), fsm, env.bot, env.db)
    await drain()
    report = env.bot.texts_to(999)[-1]
    assert f"Yetkazildi: {total - 1}" in report and "Bloklagan: 1" in report and "Xato: 0" in report, report
    assert fsm.state is None and 90 not in env.bot.copied and 91 in env.bot.copied


async def t_misc():
    assert C.chunks("x" * 3900) == ["x" * 3900] and C.chunks("") == []
    assert all(len(p) <= 3900 for p in C.chunks("\n".join("y" * 1000 for _ in range(12))))
    assert C.chunks("a" * 8000)[0] == "a" * 3900
    assert subs.parse_channel_ref("@mychannel") == "@mychannel"
    assert subs.parse_channel_ref("https://t.me/mychannel") == "@mychannel"
    assert subs.parse_channel_ref("t.me/mychannel/") == "@mychannel"
    assert subs.parse_channel_ref("-1001234567") == -1001234567
    assert subs.parse_channel_ref("https://t.me/+AbCdEf") is None and subs.parse_channel_ref("salom") is None
    from app.middlewares import parse_ref
    assert parse_ref(Msg(user(1), "/start ref_123")) == 123 and parse_ref(Msg(user(1), "/start")) is None
    assert parse_ref(Msg(user(1), "ref_5")) is None and parse_ref(Msg(user(1), None)) is None


async def main():
    for name in ("t_documents", "t_custom_size", "t_written_and_test", "t_referral_and_bonus", "t_gate", "t_recovery", "t_results", "t_extras", "t_admin"):
        with tempfile.TemporaryDirectory() as tmp:
            env = Env(tmp)
            C.ACTIVE.clear()
            subs._ok_cache.clear()
            await globals()[name](env)
            s = await env.db.stats()
            print(f"  {name} OK  (foydalanuvchilar: {s['users']}, bajarilgan: {sum(s['by_kind'].values())})")
    await t_misc()
    print("flow testlari OK")


asyncio.run(main())
