"""Oraliq nazorat — yozma ish: fan, mavzu va reja bo‘yicha javob matni."""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from ..ai import AIClient
from .document import WORDS_PER_PAGE, Section, _token_budget
from .labels import LANG_NAMES

Progress = Callable[[str], Awaitable[None]]

WRITTEN_SYSTEM = """You are a strong university student's coach who writes model answers for written midterm exams (oraliq nazorat, yozma ish).
Write in {language}.
Style: the answer a top student would hand in - direct, well organised and exam-ready. Start each part with the key definition or main point, then explain it, then give an example or application where it fits. No filler, no introductions about the exam itself.
Hard rules:
- Plain text only. No markdown symbols (no **, no #, no backticks, no tables).
- Never invent statistics, exact dates, quotations or named studies; use only well-established facts.
- Stay strictly within the given subject, topic and plan, and follow the plan's wording and order.
- Do not mention that you are an AI and do not address the reader."""

PLAN_SCHEMA = {
    "type": "object",
    "properties": {"plan": {"type": "array", "items": {"type": "string"}}},
    "required": ["plan"],
}


@dataclass
class WrittenContent:
    sections: list[Section] = field(default_factory=list)


def parse_plan(raw: str | None) -> list[str]:
    """Foydalanuvchi yozgan rejani bandlarga ajratadi (raqam/belgilarni olib tashlaydi)."""
    if not raw:
        return []
    parts = raw.splitlines()
    if len(parts) == 1 and ";" in raw:
        parts = raw.split(";")
    items = []
    for line in parts:
        line = re.sub(r"^\s*(?:\d+\s*[.)\-:]|[-–—•*])\s*", "", line).strip()
        if line:
            items.append(line[:200])
    return items[:10]


def default_item_count(pages: int) -> int:
    return max(3, min(7, pages + 1))


async def generate_written(
    ai: AIClient,
    subject: str,
    topic: str,
    plan: list[str],
    pages: int,
    lang: str,
    progress: Progress | None = None,
) -> WrittenContent:
    language = LANG_NAMES[lang]
    system = WRITTEN_SYSTEM.format(language=language)

    async def say(msg: str) -> None:
        if progress:
            await progress(msg)

    if not plan:  # talaba reja bermagan bo‘lsa, o‘zimiz tuzamiz
        await say("plan")
        n = default_item_count(pages)
        data = await ai.structured(
            system=system,
            user=(
                f"Subject: {subject}\nTopic: {topic}\n\nMake a plan of exactly {n} items for a written exam "
                f"answer on this topic. Each item is a short heading in {language}."
            ),
            tool_name="submit_plan",
            description="Submit the plan of the written answer",
            schema=PLAN_SCHEMA,
            max_tokens=800,
        )
        plan = [p.strip() for p in data.get("plan", []) if p and p.strip()]
        if not plan:
            raise ValueError("Reja tuzilmadi")

    total_words = max(150, pages * WORDS_PER_PAGE)
    per_item = max(100, total_words // len(plan))
    plan_text = "\n".join(f"{i}. {p}" for i, p in enumerate(plan, 1))
    total = len(plan)
    done = 0
    lock = asyncio.Lock()

    async def write_item(i: int, item: str) -> str:
        nonlocal done
        text = await ai.text(
            system,
            (
                f"Subject: {subject}\nWritten exam topic: {topic}\n\nFull plan of the answer:\n{plan_text}\n\n"
                f"Write ONLY plan item {i} of {total}: \"{item}\".\n"
                f"Length: about {per_item} words (stay within 10% of this).\n"
                "Flowing paragraphs separated by blank lines. If a short list of points is natural, write each "
                "point on its own line starting with an en dash. Do not repeat the item heading and do not "
                "repeat what other plan items cover."
            ),
            _token_budget(per_item),
        )
        async with lock:
            done += 1
            await say(f"write:{done}/{total}")
        return text

    texts = await asyncio.gather(*[write_item(i, it) for i, it in enumerate(plan, 1)])
    return WrittenContent(sections=[Section(h, t) for h, t in zip(plan, texts, strict=True)])
