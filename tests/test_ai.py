"""AI qatlamining mantig‘ini tarmoqsiz sinash: JSON ajratish, qayta urinish, band holati, config."""
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app.ai as ai_mod  # noqa: E402
from app.ai import AIBusy, AIError, GeminiAI, parse_json_object  # noqa: E402


class FakeHTTPError(Exception):
    def __init__(self, code, message=""):
        super().__init__(f"{code} {message}".strip())
        self.code = code


def make_gemini(sequence, fallbacks=(), per_model=None):
    """_generate_raw o‘rniga ketma-ket javob/xato beradigan Gemini obyekti (SDK shart emas).
    per_model: {model: [javoblar...]} — har bir model uchun alohida ketma-ketlik."""
    g = GeminiAI.__new__(GeminiAI)
    g._sem = asyncio.Semaphore(2)
    g._init_models("main", fallbacks)
    calls = []
    counters: dict[str, int] = {}

    async def raw(model, system, contents, max_tokens, json_mode):
        calls.append((model, json_mode) if per_model is not None else json_mode)
        seq = per_model.get(model, sequence) if per_model is not None else sequence
        i = counters.get(model, 0)
        counters[model] = i + 1
        item = seq[min(i, len(seq) - 1)]
        if item == "HANG":  # javob umuman kelmaydi (tarmoq osilib qoldi)
            await asyncio.Event().wait()
        if isinstance(item, Exception):
            raise item
        return item

    g._generate_raw = raw
    return g, calls


async def main():
    async def no_sleep(_):
        return None

    ai_mod.asyncio.sleep = no_sleep  # kutishsiz tez sinash

    # --- JSON ajratish
    assert parse_json_object('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_object('Mana natija: {"a": {"b": [1, 2]}} tamom') == {"a": {"b": [1, 2]}}
    for bad in ("matn", "[1,2]", '{"a": '):
        try:
            parse_json_object(bad)
            raise SystemExit(f"rad etilmadi: {bad}")
        except ValueError:
            pass

    schema = {"type": "object", "properties": {"x": {"type": "string"}}}

    # --- structured: birinchi javob yaroqsiz, ikkinchisi yaxshi
    g, calls = make_gemini(["bu JSON emas", '```json\n{"x": "ok"}\n```'])
    assert await g.structured("s", "u", "t", "d", schema, 100) == {"x": "ok"}
    assert calls == [True, True]

    # --- structured: ikki marta ham yaroqsiz -> AIError
    g, _ = make_gemini(["yo‘q", "yana yo‘q"])
    try:
        await g.structured("s", "u", "t", "d", schema, 100)
        raise SystemExit("AIError kutilgan edi")
    except AIError:
        pass

    # --- 503 dan keyin muvaffaqiyat (qayta urinish)
    g, calls = make_gemini([FakeHTTPError(503), FakeHTTPError(429), "javob matni"])
    assert await g.text("s", "u", 100) == "javob matni"
    assert len(calls) == 3

    # --- doimiy 429 -> AIBusy
    g, calls = make_gemini([FakeHTTPError(429)])
    try:
        await g.text("s", "u", 100)
        raise SystemExit("AIBusy kutilgan edi")
    except AIBusy:
        assert len(calls) == 3  # bitta modelda 3 urinish

    # --- 400 kabi xato qayta urinilmaydi
    g, calls = make_gemini([FakeHTTPError(400)])
    try:
        await g.text("s", "u", 100)
        raise SystemExit("xato kutilgan edi")
    except FakeHTTPError:
        assert len(calls) == 1

    # --- kunlik kvota tugadi -> kutmasdan zaxira modelga o‘tadi va asosiy model «dam oladi»
    daily = FakeHTTPError(429, "RESOURCE_EXHAUSTED quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier")
    g, calls = make_gemini([], fallbacks=("fb1", "fb2"), per_model={"main": [daily], "fb1": ["zaxira javob"]})
    assert await g.text("s", "u", 100) == "zaxira javob"
    assert calls == [("main", False), ("fb1", False)], calls
    calls.clear()
    assert await g.text("s", "u", 100) == "zaxira javob"  # asosiy model endi chetlab o‘tiladi
    assert calls == [("fb1", False)], calls

    # --- limit: 0 (bu modelga bepul kvota berilmagan) ham darhol almashtiradi
    g, calls = make_gemini([], fallbacks=("fb1",), per_model={
        "main": [FakeHTTPError(429, "Quota exceeded, limit: 0, model: main")], "fb1": ["ok"]})
    assert await g.text("s", "u", 100) == "ok" and len(calls) == 2

    # --- server «retry in 3s» desa shuncha kutadi (mos kutish), so‘ng muvaffaqiyat
    waits = []

    async def rec_sleep(t):
        waits.append(t)

    ai_mod.asyncio.sleep = rec_sleep
    g, calls = make_gemini([FakeHTTPError(429, "Please retry in 3.2s."), "bo‘ldi"])
    assert await g.text("s", "u", 100) == "bo‘ldi"
    assert waits and 4.0 <= waits[0] <= 4.3, waits
    # juda uzoq kutish so‘ralsa — kutmaydi, keyingi modelga o‘tadi
    waits.clear()
    g, calls = make_gemini([], fallbacks=("fb1",), per_model={
        "main": [FakeHTTPError(429, "retryDelay: '120s'")], "fb1": ["tez javob"]})
    assert await g.text("s", "u", 100) == "tez javob" and waits == []
    ai_mod.asyncio.sleep = no_sleep

    # --- 404 (model nomi xato) -> zaxira modelga
    g, calls = make_gemini([], fallbacks=("fb1",), per_model={"main": [FakeHTTPError(404, "not found")], "fb1": ["ok"]})
    assert await g.text("s", "u", 100) == "ok"

    # --- hamma modellar band -> AIBusy, har birida 3 urinish
    g, calls = make_gemini([FakeHTTPError(503)], fallbacks=("fb1",), per_model={})
    try:
        await g.text("s", "u", 100)
        raise SystemExit("AIBusy kutilgan edi")
    except AIBusy:
        assert [m for m, _ in calls] == ["main"] * 3 + ["fb1"] * 3, calls

    # --- hammasining kunlik kvotasi tugagan -> AIBusy (cheksiz aylanmaydi)
    g, calls = make_gemini([daily], fallbacks=("fb1",), per_model={})
    try:
        await g.text("s", "u", 100)
        raise SystemExit("AIBusy kutilgan edi")
    except AIBusy:
        assert len(calls) == 2

    # --- AI so‘rovi osilib qoldi -> chegaradan keyin qayta urinadi, keyin zaxira modelga o‘tadi
    old_to = ai_mod.AI_CALL_TIMEOUT_S
    ai_mod.AI_CALL_TIMEOUT_S = 0.05
    g, calls = make_gemini([], fallbacks=("fb1",), per_model={"main": ["HANG"], "fb1": ["HANG", "nihoyat"]})
    assert await g.text("s", "u", 100) == "nihoyat"
    assert [m for m, _ in calls] == ["main"] * 3 + ["fb1"] * 2, calls
    ai_mod.AI_CALL_TIMEOUT_S = old_to

    # --- config
    from app import config

    for k in ("BOT_TOKEN", "AI_PROVIDER", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "AI_MODEL", "ADMIN_IDS"):
        os.environ.pop(k, None)
    try:
        config.load_settings()
        raise SystemExit("BOT_TOKEN yo‘q — xato kutilgan edi")
    except RuntimeError:
        pass
    os.environ["BOT_TOKEN"] = "1:x"
    try:
        config.load_settings()
        raise SystemExit("GEMINI_API_KEY yo‘q — xato kutilgan edi")
    except RuntimeError as e:
        assert "GEMINI_API_KEY" in str(e)
    os.environ["GEMINI_API_KEY"] = "k"
    os.environ["ADMIN_IDS"] = "5, 7"
    s = config.load_settings()
    assert (s.ai_provider, s.ai_model, s.admin_ids) == ("gemini", "gemini-3.8-flash", frozenset({5, 7}))
    assert s.ai_fallbacks and "gemini-3.8-flash" not in s.ai_fallbacks
    os.environ["AI_FALLBACK_MODELS"] = "a, b, a, gemini-3.8-flash"
    assert config.load_settings().ai_fallbacks == ("a", "b")
    os.environ["AI_FALLBACK_MODELS"] = "none"
    assert config.load_settings().ai_fallbacks == ()
    del os.environ["AI_FALLBACK_MODELS"]
    os.environ.update(AI_PROVIDER="claude", ANTHROPIC_API_KEY="a")
    s = config.load_settings()
    assert (s.ai_provider, s.ai_model) == ("claude", "claude-sonnet-5-5")
    os.environ["AI_PROVIDER"] = "gpt"
    try:
        config.load_settings()
        raise SystemExit("noto‘g‘ri provayder rad etilmadi")
    except RuntimeError:
        pass

    # --- Claude ovozli kirishni qabul qilmaydi (AIUnsupported), rasm esa mumkin
    from app.ai import AIUnsupported, ClaudeAI

    c = ClaudeAI.__new__(ClaudeAI)
    c._sem = asyncio.Semaphore(1)
    c._model = "m"
    try:
        await c.text("s", "u", 10, images=[(b"x", "audio/ogg")])
        raise SystemExit("AIUnsupported kutilgan edi")
    except AIUnsupported:
        pass

    os.environ["AI_PROVIDER"] = "gemini"
    os.environ.update(LIGHT_LIMIT="7", REF_REWARD="4")
    s = config.load_settings()
    assert (s.light_limit, s.ref_reward, s.ref_welcome) == (7, 4, 1)  # REF_WELCOME standart: 1
    os.environ["LIGHT_LIMIT"] = "abc"
    try:
        config.load_settings()
        raise SystemExit("noto‘g‘ri son rad etilmadi")
    except RuntimeError as e:
        assert "LIGHT_LIMIT" in str(e)

    print("ai/config testlari OK")


asyncio.run(main())
