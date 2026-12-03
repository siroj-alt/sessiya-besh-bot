"""AI qatlamining mantig‘ini tarmoqsiz sinash: JSON ajratish, qayta urinish, band holati, config."""
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app.ai as ai_mod  # noqa: E402
from app.ai import AIBusy, AIError, GeminiAI, parse_json_object  # noqa: E402


class FakeHTTPError(Exception):
    def __init__(self, code):
        super().__init__(f"http {code}")
        self.code = code


def make_gemini(sequence):
    """_generate_raw o‘rniga ketma-ket javob/xato beradigan Gemini obyekti (SDK shart emas)."""
    g = GeminiAI.__new__(GeminiAI)
    g._sem = asyncio.Semaphore(2)
    calls = []

    async def raw(system, contents, max_tokens, json_mode):
        calls.append(json_mode)
        item = sequence[min(len(calls) - 1, len(sequence) - 1)]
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
        assert len(calls) == 4

    # --- 400 kabi xato qayta urinilmaydi
    g, calls = make_gemini([FakeHTTPError(400)])
    try:
        await g.text("s", "u", 100)
        raise SystemExit("xato kutilgan edi")
    except FakeHTTPError:
        assert len(calls) == 1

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
