"""Tarmoqsiz sinash uchun soxta AI: haqiqiy Claude chaqirilmaydi."""
from __future__ import annotations

import re


class FakeAI:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def text(self, system, user, max_tokens, images=None):
        self.calls.append("text")
        if "edit a section" in system:  # tahrirlash: qisqartirish/uzaytirish/soddalashtirish
            body = user.split("TEXT:\n", 1)[1]
            out = []
            for line in body.split("\n"):
                if line.startswith("##") or not line.strip():
                    out.append(line)
                    continue
                words = line.split()
                if user.startswith("Rewrite it SHORTER"):
                    words = words[: max(3, int(len(words) * 0.6))]
                elif user.startswith("Rewrite it LONGER"):
                    words = words + ["Qo‘shimcha", "izoh", "va", "misol."]
                else:
                    words = ["Oddiy:"] + words
                out.append(" ".join(words))
            return "\n".join(out)
        if "oral defence" in system:
            return "\n\n".join(f"{i}. Savol {i}?\nJavob: Namunaviy javob {i}." for i in range(1, 11))
        if "professional translator" in system:
            return "[TARJIMA] " + user
        if "format bibliographic" in system:
            return "\n".join(f"{i}. {ln.strip()} [formatlangan]" for i, ln in enumerate(user.split("References:\n", 1)[-1].splitlines(), 1) if ln.strip())
        if "question or a problem as text" in system:
            return "Yechim: 2+2 = 4\nJavob: 4" + (" (audio)" if images and images[0][1].startswith("audio/") else "")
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
            dm = re.search(r"have (\d)-(\d) bullets \(each at most (\d+) words\)", user)
            nb, words = (int(dm.group(2)), int(dm.group(3))) if dm else (4, 6)
            base = ["Tushuncha", "va", "uning", "ta’rifi", "asosiy", "bosqichlari", "amaliy", "misollar",
                    "afzalliklari", "cheklovlari", "hamda", "zamonaviy", "qo‘llanish", "sohalari"]
            filler = (base * 3)[: max(3, words - 2)]
            bullets = [f"{i + 1}-punkt: " + " ".join(filler) for i in range(nb)] if dm else [
                "Tushuncha va uning ta’rifi",
                "Rivojlanishning asosiy bosqichlari",
                "Amaliyotdagi qo‘llanish misollari",
                "Afzalliklari va cheklovlari",
            ]
            self.last_deck_prompt = user
            return {
                "title": "Sun’iy intellektning ta’limdagi o‘rni",
                "subtitle": "Imkoniyatlar, xavflar va amaliy qo‘llanish",
                "slides": [
                    {
                        "title": f"Asosiy g‘oya {i}",
                        "bullets": list(bullets),
                        "notes": "Bu slaydda asosiy g‘oya tushuntiriladi. Misollar bilan mustahkamlanadi.",
                    }
                    for i in range(1, n + 1)
                ],
            }
        if tool_name == "submit_plan":
            m = re.search(r"exactly (\d+) items", user)
            n = int(m.group(1)) if m else 3
            return {"plan": [f"Reja bandi {i}" for i in range(1, n + 1)]}
        if tool_name == "submit_notes":
            return {
                "title": "Fotosintez konspekti",
                "sections": [
                    {"heading": f"Bo‘lim {i}", "points": [f"Muhim fikr {i}.1", f"Muhim fikr {i}.2", f"Muhim fikr {i}.3"]}
                    for i in range(1, 5)
                ],
            }
        if tool_name == "submit_qa":
            m = re.search(r"Write (\d+) likely", user)
            n = int(m.group(1)) if m else 5
            return {"items": [{"question": f"Savol {i}?", "answer": f"Javob {i}."} for i in range(1, n + 1)]}
        if tool_name == "submit_quiz":
            m = re.search(r"exactly (\d+) multiple-choice", user)
            n = int(m.group(1)) if m else 5
            return {
                "questions": [
                    {
                        "question": f"Quiz savoli {i}?",
                        "options": ["To‘g‘ri javob", "Noto‘g‘ri 1", "Noto‘g‘ri 2", "Noto‘g‘ri 3"],
                        "correct_index": 0,
                        "explanation": "Chunki shunday.",
                    }
                    for i in range(1, n + 1)
                ]
            }
        raise AssertionError(tool_name)
