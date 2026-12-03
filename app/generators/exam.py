"""Oraliq nazorat — test: rasm (yoki matn) bo‘yicha javoblarni aniq va ravon chiqarish."""
from __future__ import annotations

import re

from ..ai import AIClient
from .text_utils import clean_text

TEST_SYSTEM = """You are an expert university tutor who solves multiple-choice tests that a student sends as photos and/or text.
Work in two steps.
1) Inside <work>...</work>: go through EVERY question one by one. Read the question and ALL its options carefully, reason it out, and do the calculation when there is one. This part is scratch work and the student never sees it.
2) Inside <final>...</final>: the clean result for the student.

Rules for <final>:
- Plain text only, no markdown symbols.
- The first line is exactly: Javoblar:
- Then one line per question in the form: 1) B — short reason (at most 12 words). Keep the numbering exactly as printed in the test. Write the short reason in the language of the test.
- Pick exactly one option per question.
- If you are less than ~70% sure of an answer, add " (ishonch past)" at the end of that line.
- If a question or its options are unreadable or cut off in the photo, write: N) ? — o‘qib bo‘lmadi
- Do not mention that you are an AI and do not add anything outside the lines above."""

_FINAL = re.compile(r"<final>(.*?)</final>", re.DOTALL | re.IGNORECASE)
_WORK = re.compile(r"<work>.*?</work>", re.DOTALL | re.IGNORECASE)


def extract_final(raw: str) -> str:
    """Modelning ichki yechim qismini (<work>) tashlab, faqat <final> matnini qaytaradi."""
    m = _FINAL.search(raw)
    if m:
        return clean_text(m.group(1))
    # <final> yopilmagan bo‘lishi mumkin
    if "<final>" in raw.lower():
        tail = re.split(r"<final>", raw, flags=re.IGNORECASE)[-1]
        return clean_text(tail)
    stripped = _WORK.sub("", raw)
    if "<work>" in stripped.lower():  # <work> ichida uzilib qolgan — natija yo‘q
        raise ValueError("Javob tugallanmadi")
    return clean_text(stripped)


async def answer_test(
    ai: AIClient, text: str | None, images: list[tuple[bytes, str]] | None = None
) -> str:
    user = text.strip() if text and text.strip() else "Solve the test shown in the attached image(s)."
    if images and len(images) > 1:
        user += f"\n\n(The test is split across {len(images)} photos, in order. Number the answers continuously as printed.)"
    raw = await ai.text(TEST_SYSTEM, user, max_tokens=9000, images=images)
    result = extract_final(raw)
    if not result:
        raise ValueError("Bo‘sh javob")
    return result
