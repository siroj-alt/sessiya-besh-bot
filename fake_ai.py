"""Tarmoqsiz sinash uchun soxta AI: haqiqiy Claude chaqirilmaydi."""
from __future__ import annotations

import re


class FakeAI:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def text(self, system, user, max_tokens, images=None):
        self.calls.append("text")
        m = re.search(r"about (\d+) words", user)
        words = int(m.group(1)) if m else 120
        sentence = (
            "Bu mavzu zamonaviy fan va amaliyotda muhim o‘rin tutadi, chunki u bilimlarni tizimlashtirish "
            "va ularni real vaziyatlarda qo‘llash imkonini beradi. "
        )
        paras = []
        total = 0
        sent_words = len(sentence.split())
        while total < words:
            paras.append((sentence * 4).strip())
            total += sent_words * 4
        body = "\n\n".join(paras)
        mm = re.search(r"'## (\d+)\.1\.", user)
        if mm:
            n = mm.group(1)
            half = len(paras) // 2 or 1
            body = (
                f"## {n}.1. Asosiy tushunchalar\n\n" + "\n\n".join(paras[:half])
                + f"\n\n## {n}.2. Amaliy jihatlari\n\n" + "\n\n".join(paras[half:])
            )
        if images or "Solve the test" in user or "multiple-choice" in user:
            return (
                "<work>1-savol: variantlarni ko‘rib chiqdim, B to‘g‘ri.\n2-savol: hisob-kitob 6*7=42.</work>\n"
                "<final>Javoblar:\n1) B — ta’rifga mos keladi\n2) D — 6*7=42 (ishonch past)</final>"
            )
        return body

    async def structured(self, system, user, tool_name, description, schema, max_tokens):
        self.calls.append(tool_name)
        if tool_name == "submit_outline":
            m = re.search(r"exactly (\d+) main chapters", user)
            n = int(m.group(1)) if m else 3
            return {
                "title": "Sun’iy intellektning ta’limdagi o‘rni",
                "chapters": [
                    {"heading": f"Nazariy asoslar va rivojlanish bosqichi {i}", "key_points": ["a", "b", "c"]}
                    for i in range(1, n + 1)
                ],
                "references": [
                    "O‘zbekiston Respublikasining «Ta’lim to‘g‘risida»gi Qonuni. lex.uz",
                    "Ta’lim nazariyasi asoslari. Darslik. Toshkent, 2020.",
                ],
            }
        if tool_name == "submit_slides":
            m = re.search(r"exactly (\d+) content slides", user)
            n = int(m.group(1)) if m else 6
            return {
                "title": "Sun’iy intellektning ta’limdagi o‘rni",
                "subtitle": "Imkoniyatlar, xavflar va amaliy qo‘llanish",
                "slides": [
                    {
                        "title": f"Asosiy g‘oya {i}",
                        "bullets": [
                            "Tushuncha va uning ta’rifi",
                            "Rivojlanishning asosiy bosqichlari",
                            "Amaliyotdagi qo‘llanish misollari",
                            "Afzalliklari va cheklovlari",
                        ],
                        "notes": "Bu slaydda asosiy g‘oya tushuntiriladi. Misollar bilan mustahkamlanadi.",
                    }
                    for i in range(1, n + 1)
                ],
            }
        if tool_name == "submit_plan":
            m = re.search(r"exactly (\d+) items", user)
            n = int(m.group(1)) if m else 3
            return {"plan": [f"Reja bandi {i}" for i in range(1, n + 1)]}
        raise AssertionError(tool_name)
