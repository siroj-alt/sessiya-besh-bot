"""Generatorlar uchun tutun-test: python -I tests/smoke.py (loyiha ildizidan)."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_ai import FakeAI  # noqa: E402

from app.generators.exam import answer_test, extract_final  # noqa: E402
from app.generators.written import parse_plan  # noqa: E402
from app.pipeline import produce_order  # noqa: E402

OUT = Path("/tmp/sessiya_out")
TITUL = "Toshkent axborot texnologiyalari universiteti\nDI-21-guruh\nKarimov Siroj\nProf. A. Aliyev"


async def main() -> None:
    ai = FakeAI()
    seen: list[str] = []

    async def progress(t: str) -> None:
        seen.append(t)

    cases = [
        dict(kind="referat", subject="Pedagogika", topic="Sun’iy intellektning ta’limdagi o‘rni", size=12, lang="uz", titul=TITUL),
        dict(kind="mustaqil", subject="Informatika", topic="Algoritmlar murakkabligi", size=6, lang="ru", titul=None),
        dict(kind="taqdimot", subject="Pedagogika", topic="Sun’iy intellektning ta’limdagi o‘rni", size=12, lang="uz", titul=TITUL),
        dict(kind="yozma", subject="Fizika", topic="Nyuton qonunlari", size=4, lang="uz",
             plan=parse_plan("1. Birinchi qonun\n2) Ikkinchi qonun\n- Uchinchi qonun\n• Amaliy misollar")),
        dict(kind="yozma", subject="Fizika", topic="Nyuton qonunlari", size=2, lang="uz", plan=[]),
    ]
    for c in cases:
        built = await produce_order(ai, c, OUT, progress)
        print(f"{c['kind']:9} -> {built.filename} ({built.path.stat().st_size} bayt)")
        assert built.content, "mazmun saqlanmagan"
        built.path.rename(OUT / built.filename)

    ans = await answer_test(ai, None, [(b"\xff\xd8fake", "image/jpeg")])
    assert ans.startswith("Javoblar:") and "<work>" not in ans and "6*7" in ans, ans
    print("test javobi:", ans.replace("\n", " | "))
    assert extract_final("<work>x</work><final>Javoblar:\n1) A</final>") == "Javoblar:\n1) A"
    assert extract_final("<work>x</work>Javoblar:\n1) A") == "Javoblar:\n1) A"
    assert extract_final("<work>x</work><final>Javoblar:\n1) A") == "Javoblar:\n1) A"  # yopilmagan
    try:
        extract_final("<work>yarim qolgan")
        raise SystemExit("uzilgan javob rad etilmadi")
    except ValueError:
        pass
    assert parse_plan("1. a\n2) b\n- c\n• d\n\n  ") == ["a", "b", "c", "d"]
    assert parse_plan("a; b; c") == ["a", "b", "c"] and parse_plan(None) == []
    print("progress:", seen[:4], "...", seen[-2:])


asyncio.run(main())
