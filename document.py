"""Referat va mustaqil ish matnini bosqichma-bosqich yozadi: avval reja, keyin har bir bo‘lim."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from ..ai import AIClient
from .labels import LANG_NAMES

Progress = Callable[[str], Awaitable[None]]

WORDS_PER_PAGE = 230  # A4, 14 pt, 1.5 oraliq, o‘zbekcha uzun so‘zlar (sarlavhalar bilan)


@dataclass
class Section:
    heading: str
    body: str


@dataclass
class DocContent:
    title: str
    chapters: list[Section] = field(default_factory=list)
    intro: str = ""
    conclusion: str = ""
    references: list[str] = field(default_factory=list)


WRITER_SYSTEM = """You are an experienced university lecturer and academic writer who prepares model study papers for students.
Write in {language}. Style: clear, well-organised academic prose suitable for an undergraduate paper.
Hard rules:
- Plain text only. No markdown symbols (no **, no backticks, no tables, no bullet lists unless the content is truly a list).
- Never invent statistics, exact dates, quotations, laws or named studies. Use a specific figure or fact only if it is widely established; otherwise describe the idea in general terms.
- Do not mention that you are an AI and do not address the reader directly.
- Do not repeat material that belongs to other sections of the paper."""

OUTLINE_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "Polished final title of the paper"},
        "chapters": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "heading": {"type": "string", "description": "Chapter heading without a number"},
                    "key_points": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["heading", "key_points"],
            },
        },
        "references": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "chapters", "references"],
}

KIND_HINTS = {
    "referat": "a referat (a short review paper that surveys and summarises the topic)",
    "mustaqil": (
        "a mustaqil ish (independent study assignment): more applied than a referat, with concrete "
        "examples, step-by-step explanations, mini-cases or worked calculations wherever the subject allows"
    ),
}


def plan_sizes(pages: int) -> tuple[int, int, int, int]:
    """(asosiy bo‘limlar soni, kirish so‘zlari, xulosa so‘zlari, har bir bo‘lim so‘zlari)."""
    content_pages = max(3, pages - 2)  # titul va reja varag‘i chiqariladi
    total_words = content_pages * WORDS_PER_PAGE
    n_main = max(3, min(7, round(content_pages / 2.5)))
    intro = max(150, int(total_words * 0.10))
    concl = max(130, int(total_words * 0.08))
    per_chapter = max(250, (total_words - intro - concl) // n_main)
    return n_main, intro, concl, per_chapter


def _token_budget(words: int) -> int:
    # O‘zbek tilida so‘z ~3 token; zaxira bilan
    return min(8000, int(words * 3.6) + 600)


def _ctx(kind: str, subject: str, topic: str, extra: str | None) -> str:
    lines = [
        f"Paper type: {KIND_HINTS[kind]}",
        f"Subject (course): {subject}",
        f"Topic: {topic}",
    ]
    if extra:
        lines.append(f"Student's own requirements / assignment text (follow them): {extra}")
    return "\n".join(lines)


async def generate_document(
    ai: AIClient,
    kind: str,
    subject: str,
    topic: str,
    pages: int,
    lang: str,
    extra: str | None = None,
    progress: Progress | None = None,
) -> DocContent:
    language = LANG_NAMES[lang]
    system = WRITER_SYSTEM.format(language=language)
    n_main, intro_words, concl_words, chapter_words = plan_sizes(pages)
    ctx = _ctx(kind, subject, topic, extra)

    async def say(msg: str) -> None:
        if progress:
            await progress(msg)

    # 1) Reja
    await say("plan")
    outline = await ai.structured(
        system=system,
        user=(
            f"{ctx}\n\nPlan the paper. Return exactly {n_main} main chapters (the introduction and the "
            f"conclusion are written separately, do not include them). Each chapter gets a short heading in "
            f"{language} and 3-5 key points that the chapter must cover; chapters must not overlap. "
            "Also give 6-9 sources for the reference list: prefer official legal acts (e.g. lex.uz), widely "
            "used textbooks and reputable organisations' websites that you are confident really exist. "
            "Do NOT invent books, authors or page numbers - if you cannot recall exact bibliographic details "
            "of a source, leave it out. Format each source as one line in the usual academic style of "
            f"{language}."
        ),
        tool_name="submit_outline",
        description="Submit the outline of the paper",
        schema=OUTLINE_SCHEMA,
        max_tokens=2500,
    )
    chapters = [c for c in outline.get("chapters", []) if c.get("heading")]
    if not chapters:
        raise ValueError("Reja bo‘sh qaytdi")
    title = (outline.get("title") or topic).strip()
    headings = [c["heading"].strip() for c in chapters]
    outline_text = "\n".join(f"{i}. {h}" for i, h in enumerate(headings, 1))

    # 2) Bo‘limlarni parallel yozish
    total = len(chapters) + 2
    done = 0
    lock = asyncio.Lock()

    async def tick() -> None:
        nonlocal done
        async with lock:
            done += 1
            await say(f"write:{done}/{total}")

    def base_prompt(section_name: str, number: str, words: int, guidance: str, key_points: list[str]) -> str:
        pts = "\n".join(f"- {p}" for p in key_points) if key_points else "(use your judgement)"
        return (
            f"{ctx}\n\nFull outline of the paper:\n{outline_text}\n\n"
            f"Write ONLY this part: \"{section_name}\"{number}.\n"
            f"Key points to cover:\n{pts}\n\n"
            f"Length: about {words} words (stay within 10% of this).\n{guidance}\n"
            "Output only the body text, without repeating the section heading."
        )

    async def write_intro() -> str:
        text = await ai.text(
            system,
            base_prompt(
                "Introduction",
                "",
                intro_words,
                "Cover: relevance of the topic, aim and tasks of the paper, object and subject in brief, "
                "and the structure of the paper. Flowing paragraphs, no subsections.",
                [],
            ),
            _token_budget(intro_words),
        )
        await tick()
        return text

    async def write_conclusion() -> str:
        text = await ai.text(
            system,
            base_prompt(
                "Conclusion",
                "",
                concl_words,
                "Summarise the main findings of each chapter and give a closing assessment. "
                "No new facts, no subsections.",
                [],
            ),
            _token_budget(concl_words),
        )
        await tick()
        return text

    async def write_chapter(i: int, ch: dict) -> str:
        guidance = (
            f"Split the chapter into 2 or 3 subsections. Start each subsection with its own line in the form "
            f"'## {i}.1. Subsection title' (then {i}.2., {i}.3.). Under each, write paragraphs separated by "
            "blank lines. Do not write a heading for the chapter itself."
        )
        text = await ai.text(
            system,
            base_prompt(ch["heading"], f" (chapter {i} of {len(chapters)})", chapter_words, guidance, ch.get("key_points", [])),
            _token_budget(chapter_words),
        )
        await tick()
        return text

    results = await asyncio.gather(
        write_intro(),
        *[write_chapter(i, ch) for i, ch in enumerate(chapters, 1)],
        write_conclusion(),
    )
    intro, *chapter_texts, conclusion = results

    refs = [r.strip() for r in outline.get("references", []) if r and r.strip()]
    return DocContent(
        title=title,
        chapters=[Section(h, t) for h, t in zip(headings, chapter_texts, strict=True)],
        intro=intro,
        conclusion=conclusion,
        references=refs,
    )
