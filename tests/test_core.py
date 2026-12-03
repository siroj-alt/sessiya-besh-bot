"""Baza, limit/bonus, generatorlar va fayl yig‘ish mantig‘i (tarmoqsiz, soxta AI bilan)."""
import asyncio
import json
import random
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from fake_ai import FakeAI  # noqa: E402

from app import billing  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db import Database  # noqa: E402
from app.generators.files import FileError, extract_text  # noqa: E402
from app.generators.presentation import THEMES  # noqa: E402
from app.generators.serialize import from_dict, to_dict  # noqa: E402
from app.generators.study import (  # noqa: E402
    edit_content, format_refs, make_defense, make_notes, make_qa, make_quiz,
    sanitize_quiz, solve, split_for_translation, translate_text,
)
from app.pipeline import edit_order, produce_order, render_order  # noqa: E402


def mk_settings(tmp, **kw):
    base = dict(
        bot_token="t", ai_provider="gemini", ai_api_key="k", ai_model="m", ai_fallbacks=(), admin_ids=frozenset({999}),
        daily_limit=2, light_limit=3, ref_reward=2, ref_welcome=1, max_parallel_ai=3,
        db_path=Path(tmp) / "db.sqlite3", out_dir=Path(tmp) / "out",
    )
    base.update(kw)
    return Settings(**base)


async def test_db(tmp):
    st = mk_settings(tmp)
    db = Database(st.db_path)
    for uid in (1, 2, 3, 4):
        await db.upsert_user(uid, f"u{uid}", f"User {uid}")

    # --- asosiy limit -> bonus -> rad
    ids = [await billing.reserve(db, st, 1, "referat", "t") for _ in range(2)]
    assert all(ids)
    assert await billing.reserve(db, st, 1, "referat", "t") is None  # limit tugadi, bonus yo‘q
    await db.add_bonus(1, 1)
    bonus_order = await billing.reserve(db, st, 1, "taqdimot", "t")
    assert bonus_order, "bonus sarflanishi kerak"
    q = await db.quota(1, 2, 3)
    assert q["bonus"] == 0 and q["daily_left"] == 0
    await db.fail_order(bonus_order, "xato")
    assert (await db.quota(1, 2, 3))["bonus"] == 1, "xato bo‘lsa bonus qaytariladi"
    await db.fail_order(bonus_order, "yana")  # ikki marta qaytarilmasin
    assert (await db.quota(1, 2, 3))["bonus"] == 1
    # bonusga olingan buyurtma kunlik hisobga kirmaydi
    b2 = await billing.reserve(db, st, 1, "mustaqil", "t")
    await billing.complete(db, st, b2)
    assert (await db.quota(1, 2, 3))["heavy_used"] == 2

    # xato buyurtma limitni sarflamaydi
    await db.fail_order(ids[0], "x")
    assert (await db.quota(1, 2, 3))["daily_left"] == 1

    # --- yengil limit alohida
    for _ in range(3):
        assert await billing.reserve(db, st, 2, "quiz", "t")
    assert await billing.reserve(db, st, 2, "ask", "t") is None
    assert await billing.reserve(db, st, 2, "referat", "t"), "yengil limit og‘ir limitga ta’sir qilmaydi"
    # admin cheksiz
    for _ in range(10):
        assert await billing.reserve(db, st, 999, "referat", "t")
    assert await billing.can_order(db, st, 2, "quiz") is False
    assert await billing.can_order(db, st, 999, "quiz") is True

    # --- sozlamalarni admin o‘zgartiradi
    await db.set_setting("daily_limit", "10")
    assert (await billing.get_limits(db, st)).daily_limit == 10
    await db.set_setting("daily_limit", "xato")
    assert (await billing.get_limits(db, st)).daily_limit == 2  # yaroqsiz qiymat -> .env dagi standart
    await db.set_setting("daily_limit", "2")

    # --- referal
    assert await db.upsert_user(10, "n", "New", ref_by=3, welcome_bonus=1) is True
    assert (await db.get_user(10))["ref_by"] == 3 and (await db.get_user(10))["bonus"] == 1
    assert await db.upsert_user(10, "n", "New", ref_by=4, welcome_bonus=1) is False  # mavjud — o‘zgarmaydi
    assert (await db.get_user(10))["ref_by"] == 3
    await db.upsert_user(11, "s", "Self", ref_by=11, welcome_bonus=1)
    assert (await db.get_user(11))["ref_by"] is None and (await db.get_user(11))["bonus"] == 0
    await db.upsert_user(12, "g", "Ghost", ref_by=777, welcome_bonus=1)  # bazada yo‘q referrer
    assert (await db.get_user(12))["ref_by"] is None
    o = await billing.reserve(db, st, 10, "quiz", "t")  # yengil buyurtma referalni ishga tushirmaydi
    assert await billing.complete(db, st, o) is None
    o = await billing.reserve(db, st, 10, "referat", "t")
    info = await billing.complete(db, st, o)
    assert info == {"referrer": 3, "reward": 2, "invitee": 10}, info
    assert (await db.get_user(3))["bonus"] == 2 and await db.referral_count(3) == 1
    o = await billing.reserve(db, st, 10, "referat", "t")
    assert await billing.complete(db, st, o) is None, "referal bonusi faqat bir marta"

    # --- kanallar va obuna bonusi
    cid = await db.add_channel(-1001, "Kanal", "kanal", None, mandatory=True, reward=3)
    assert cid == await db.add_channel(-1001, "Kanal 2", "kanal", None)  # takroran qo‘shish — yangilanadi
    chans = await db.list_channels()
    assert len(chans) == 1 and chans[0]["title"] == "Kanal 2" and chans[0]["reward"] == 3
    assert await db.claim_channel_bonus(4, cid, 3) is True
    assert await db.claim_channel_bonus(4, cid, 3) is False
    assert (await db.get_user(4))["bonus"] == 3 and await db.claimed_channels(4) == {cid}
    await db.update_channel(cid, active=0, bogus=1)
    assert (await db.list_channels(only_active=True)) == []
    await db.delete_channel(cid)
    assert await db.list_channels() == [] and await db.claimed_channels(4) == set()

    # --- payload: faqat oxirgi KEEP_PAYLOADS ta ish saqlanadi
    for i in range(25):
        o = await billing.reserve(db, st, 999, "referat", f"t{i}")
        await billing.complete(db, st, o, {"data": {"i": i}, "content": {}})
    works = await db.list_works(999, 50)
    assert len(works) == 20 and works[0]["topic"] == "t24", len(works)
    assert (await db.get_order(works[0]["id"]))["payload"]["data"] == {"i": 24}

    # --- statistika
    s = await db.stats()
    assert s["users"] == 7 and s["invited"] == 1 and s["by_kind"]["referat"] > 0


async def test_migration(tmp):
    """Eski sxemadagi baza yangi ustunlar bilan ochilishi kerak."""
    path = Path(tmp) / "old.sqlite3"
    c = sqlite3.connect(path)
    c.executescript(
        "CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT, full_name TEXT, created_at INTEGER NOT NULL);"
        "CREATE TABLE orders(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, kind TEXT NOT NULL,"
        " topic TEXT NOT NULL, status TEXT NOT NULL, error TEXT, created_at INTEGER NOT NULL, finished_at INTEGER);"
        "INSERT INTO users VALUES(1,'a','A',1); INSERT INTO orders(user_id,kind,topic,status,created_at) VALUES(1,'referat','x','done',1);"
    )
    c.commit()
    c.close()
    db = Database(path)
    u = await db.get_user(1)
    assert u["bonus"] == 0 and u["ref_by"] is None
    Database(path)  # ikkinchi ochilish xato bermaydi
    assert (await db.stats())["users"] == 1


async def test_generators(tmp):
    out = Path(tmp) / "gen"
    ai = FakeAI()
    TITUL = "TATU\nDI-21\nSiroj\nProf. Aliyev"

    # --- fayl yig‘ish, serializatsiya, qayta yig‘ish (AI siz)
    for data in (
        dict(kind="referat", subject="Pedagogika", topic="AI", size=8, lang="uz", titul=TITUL),
        dict(kind="mustaqil", subject="Informatika", topic="Algoritmlar", size=6, lang="ru", titul=None),
        dict(kind="yozma", subject="Fizika", topic="Nyuton", size=2, lang="uz", plan=["Birinchi", "Ikkinchi"]),
        dict(kind="taqdimot", subject="Pedagogika", topic="AI", size=10, lang="en", titul=TITUL),
    ):
        built = await produce_order(ai, data, out)
        json.dumps(built.content)  # JSON ga o‘tishi shart
        path, name = render_order(data, built.content, out)
        assert path.stat().st_size > 5000 and name.endswith((".docx", ".pptx"))
        assert from_dict(data["kind"], to_dict(data["kind"], from_dict(data["kind"], built.content))) is not None
        path.unlink()
        built.path.unlink()

    # --- taqdimot: barcha dizaynlar yig‘iladi va ranglari farq qiladi
    deck = await produce_order(ai, dict(kind="taqdimot", subject="X", topic="Y", size=10, lang="uz"), out)
    sizes = {}
    for theme in THEMES:
        p, _ = render_order(dict(kind="taqdimot", subject="X", topic="Y", lang="uz", theme=theme), deck.content, out)
        sizes[theme] = p.read_bytes()
        p.unlink()
    assert len(set(sizes.values())) == len(THEMES), "dizaynlar bir xil chiqmasligi kerak"
    p, _ = render_order(dict(kind="taqdimot", subject="X", topic="Y", lang="uz", theme="noma’lum"), deck.content, out)
    p.unlink()  # noma’lum dizayn -> standart, xatosiz

    # --- tahrirlash
    doc = await produce_order(ai, dict(kind="referat", subject="P", topic="T", size=8, lang="uz"), out)
    base = from_dict("referat", doc.content)
    for mode in ("short", "long", "simple"):
        e = await edit_order(ai, dict(kind="referat", subject="P", topic="T", lang="uz"), doc.content, mode, out)
        new = from_dict("referat", e.content)
        assert [c.heading for c in new.chapters] == [c.heading for c in base.chapters]
        assert new.references == base.references and new.title == base.title
        la, lb = len(" ".join(c.body for c in base.chapters)), len(" ".join(c.body for c in new.chapters))
        if mode == "short":
            assert lb < la * 0.8, (la, lb)
        if mode == "long":
            assert lb > la
        assert "##" in "".join(c.body for c in new.chapters), "kichik sarlavhalar saqlanishi kerak"
        e.path.unlink()
    try:
        await edit_content(ai, "referat", base, "noma’lum")
        raise SystemExit("noma’lum rejim rad etilishi kerak")
    except ValueError:
        pass
    try:
        await edit_content(ai, "taqdimot", from_dict("taqdimot", deck.content), "short")
        raise SystemExit("taqdimot tahrirlanmasligi kerak")
    except ValueError:
        pass

    # --- konspekt / shpargalka / savol-javob
    notes = await make_notes(ai, "Fotosintez haqida matn " * 10, "konspekt")
    assert notes.title and len(notes.sections) == 4 and notes.sections[0].body.startswith("– ")
    from app.generators.docx_builder import build_notes_docx, build_text_docx

    for compact in (False, True):
        p = build_notes_docx(out / f"n{compact}.docx", notes.title, notes.sections, compact)
        assert p.stat().st_size > 3000
    build_text_docx(out / "t.docx", "", "Birinchi abzats.\n\nIkkinchi abzats.")
    qa = await make_qa(ai, "matn", 12)
    assert len(qa) == 12 and qa[0] == ("Savol 1?", "Javob 1.")

    # --- quiz
    quiz = await make_quiz(ai, "Fotosintez", 7, topic_only=True)
    assert len(quiz) == 7
    for q in quiz:
        assert q.options[q.correct] == "To‘g‘ri javob" and len(q.options) == 4
    assert len({q.correct for q in await make_quiz(ai, "x" * 50, 15)}) > 1, "to‘g‘ri javob o‘rni aralashishi kerak"
    raw = [
        {"question": "Q" * 400, "options": ["A" * 150, "B", "C"], "correct_index": 0, "explanation": "E" * 300},
        {"question": "bir xil", "options": ["a", "A", "b"], "correct_index": 0, "explanation": ""},  # takror
        {"question": "indeks xato", "options": ["a", "b"], "correct_index": 5, "explanation": ""},
        {"question": "", "options": ["a", "b"], "correct_index": 0, "explanation": ""},
        {"question": "yaxshi", "options": ["a", "b"], "correct_index": "1", "explanation": ""},
        {"question": "kam variant", "options": ["a"], "correct_index": 0, "explanation": ""},
    ]
    clean = sanitize_quiz(raw, random.Random(1))
    assert [q.question[:5] for q in clean] == ["QQQQQ", "yaxsh"], clean
    assert len(clean[0].question) == 300 and all(len(o) <= 100 for o in clean[0].options) and len(clean[0].explanation) == 200
    assert clean[0].options[clean[0].correct].startswith("AAAA") and clean[1].options[clean[1].correct] == "b"

    # --- himoya, tarjima, adabiyotlar, masala
    d = await make_defense(ai, "Pedagogika", "AI", "1. A\n2. B", "uz")
    assert d.count("Javob:") == 10
    assert "Javob:" in await make_defense(ai, "", "Mavzu", "", None)
    big = "\n\n".join(f"Abzats {i}. " + "gap. " * 200 for i in range(10))
    chunks = split_for_translation(big)
    assert all(len(c) <= 3500 for c in chunks) and "".join(c.replace("\n\n", "") for c in chunks).count("Abzats") == 10
    assert split_for_translation("   ") == []
    one_long = "Gap bor. " * 1000
    assert all(len(c) <= 3500 for c in split_for_translation(one_long))
    tr = await translate_text(ai, big, "ru")
    assert tr.count("[TARJIMA]") == len(chunks)
    refs = await format_refs(ai, "Karimov A. Pedagogika 2020\nLex.uz qonun", "gost")
    assert refs.count("[formatlangan]") == 2
    assert "Javob: 4" in await solve(ai, "2+2?")
    assert "(audio)" in await solve(ai, None, [(b"x", "audio/ogg")])

    # --- fayldan matn
    assert extract_text("Salom dunyo " * 10 .encode() if False else ("Salom dunyo " * 10).encode(), "a.txt").startswith("Salom")
    docx_bytes = (out / "t.docx").read_bytes()
    assert "Birinchi abzats" in extract_text(docx_bytes, "ISH.DOCX")
    pptx_path, _ = render_order(dict(kind="taqdimot", subject="X", topic="Y", lang="uz"), deck.content, out)
    assert "Asosiy g‘oya 1" in extract_text(pptx_path.read_bytes(), "d.pptx")
    for bad, name, msg in ((b"x" * 5, "a.txt", "matn topilmadi"), (b"zzz", "a.exe", "formatlar"), (b"zzz", "a.docx", "DOCX")):
        try:
            extract_text(bad, name)
            raise SystemExit(f"{name} rad etilmadi")
        except FileError as e:
            assert msg.lower() in str(e).lower(), (name, str(e))
    try:
        extract_text(b"x" * (16 * 1024 * 1024), "a.txt")
        raise SystemExit("katta fayl rad etilmadi")
    except FileError:
        pass
    # PDF: DOCX dan LibreOffice orqali (mavjud bo‘lsa)
    import shutil
    import subprocess

    if shutil.which("soffice"):
        subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(out), str(out / "t.docx")],
                       check=True, capture_output=True, timeout=120)
        assert "Ikkinchi abzats" in extract_text((out / "t.pdf").read_bytes(), "t.pdf")
        print("   PDF o‘qish OK")
    else:
        print("   (soffice yo‘q — PDF o‘qish sinalmadi)")


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        await test_db(tmp)
        await test_migration(tmp)
        await test_generators(tmp)
    print("core testlari OK")


asyncio.run(main())
