"""O‘quv yordamchilari: konspekt, shpargalka, savol-javob, quiz, himoya savollari, tarjima, adabiyotlar formati,
masala yechish va tayyor ishni tahrirlash (qisqaroq / batafsilroq / soddaroq)."""
from __future__ import annotations

import asyncio
import random
import re
from dataclasses import dataclass, field

from ..ai import AIClient
from .document import DocContent, Section
from .labels import LANG_NAMES
from .presentation import DeckContent
from .text_utils import clean_text
from .written import WrittenContent

MAX_MATERIAL_CHARS = 30000
Media = list[tuple[bytes, str]]

STUDY_SYSTEM = """You are a patient, precise university tutor who helps a student study.
Work ONLY from the study material the student provides (text and/or photos). Do not add facts that are not supported by it, and never invent numbers, dates, names or quotations.
Write in the same language as the material (if it is unclear, write in Uzbek, Latin script).
Plain text only: no markdown symbols."""

NOTES_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "heading": {"type": "string"},
                    "points": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["heading", "points"],
            },
        },
    },
    "required": ["title", "sections"],
}

QA_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"question": {"type": "string"}, "answer": {"type": "string"}},
                "required": ["question", "answer"],
            },
        }
    },
    "required": ["items"],
}

QUIZ_SCHEMA = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "question": {"type": "string", "description": "At most 250 characters"},
                    "options": {
                        "type": "array",
                        "items": {"type": "string", "description": "At most 90 characters"},
                        "description": "Exactly 4 options, only one is correct",
                    },
                    "correct_index": {"type": "integer", "description": "0-based index of the correct option"},
                    "explanation": {"type": "string", "description": "Why it is correct, at most 180 characters"},
                },
                "required": ["question", "options", "correct_index", "explanation"],
            },
        }
    },
    "required": ["questions"],
}


def trim_material(text: str) -> str:
    text = text.strip()
    if len(text) > MAX_MATERIAL_CHARS:
        text = text[:MAX_MATERIAL_CHARS]
    return text


def _material_block(material: str, media: Media | None) -> str:
    parts = []
    if material.strip():
        parts.append(f"STUDY MATERIAL:\n{trim_material(material)}")
    if media:
        parts.append(f"(The study material also includes the {len(media)} attached photo(s); read them carefully.)")
    return "\n\n".join(parts) or "(no material)"


# ------------------------------------------------------------------ konspekt / shpargalka

@dataclass
class NotesContent:
    title: str
    sections: list[Section] = field(default_factory=list)  # body — "– " bilan boshlanuvchi qatorlar


async def make_notes(ai: AIClient, material: str, kind: str, media: Media | None = None) -> NotesContent:
    """kind: 'konspekt' (batafsil, tartibli) yoki 'shpargalka' (juda ixcham, imtihon uchun)."""
    if kind == "shpargalka":
        brief = (
            "Make a CHEAT SHEET (shpargalka) for the exam: only the most important definitions, formulas, "
            "rules, dates and key facts. Very compact: 6-10 sections, 3-6 short points each, each point at most "
            "20 words. No filler."
        )
    else:
        brief = (
            "Make well-organised STUDY NOTES (konspekt): follow the logic of the material, 5-10 sections with "
            "clear headings, 3-7 points each. Keep definitions exact; explain briefly in your own words."
        )
    data = await ai.structured(
        system=STUDY_SYSTEM,
        user=f"{brief}\n\n{_material_block(material, media)}",
        tool_name="submit_notes",
        description="Submit the notes",
        schema=NOTES_SCHEMA,
        max_tokens=7000,
    )
    sections = []
    for s in data.get("sections", []):
        points = [clean_text(p).lstrip("–- ").strip() for p in s.get("points", []) if p and p.strip()]
        if s.get("heading") and points:
            sections.append(Section(s["heading"].strip(), "\n".join(f"– {p}" for p in points)))
    if not sections:
        raise ValueError("Konspekt bo‘sh chiqdi")
    return NotesContent(title=(data.get("title") or "Konspekt").strip(), sections=sections)


async def make_qa(ai: AIClient, material: str, n: int = 12, media: Media | None = None) -> list[tuple[str, str]]:
    data = await ai.structured(
        system=STUDY_SYSTEM,
        user=(
            f"Write {n} likely exam questions about the material, each with a short, correct answer "
            f"(1-3 sentences) that the student can learn by heart.\n\n{_material_block(material, media)}"
        ),
        tool_name="submit_qa",
        description="Submit question-answer pairs",
        schema=QA_SCHEMA,
        max_tokens=5000,
    )
    items = [
        (clean_text(i["question"]), clean_text(i["answer"]))
        for i in data.get("items", [])
        if i.get("question", "").strip() and i.get("answer", "").strip()
    ]
    if not items:
        raise ValueError("Savol-javob bo‘sh chiqdi")
    return items


# ------------------------------------------------------------------ quiz (Telegram viktorina)

@dataclass
class QuizQ:
    question: str
    options: list[str]
    correct: int
    explanation: str = ""


def sanitize_quiz(raw: list[dict], rng: random.Random | None = None) -> list[QuizQ]:
    """Telegram viktorina cheklovlariga moslaydi (savol ≤300, variant ≤100, izoh ≤200) va variantlarni aralashtiradi
    (modellar to‘g‘ri javobni ko‘pincha birinchi qilib qo‘yadi)."""
    rng = rng or random.Random()
    out: list[QuizQ] = []
    for q in raw:
        question = clean_text(str(q.get("question", ""))).strip()
        opts = [clean_text(str(o)).strip() for o in q.get("options", []) if str(o).strip()]
        try:
            idx = int(q.get("correct_index"))
        except (TypeError, ValueError):
            continue
        if not question or len(opts) < 2 or not 0 <= idx < len(opts):
            continue
        opts = opts[:10]
        if idx >= len(opts):
            continue
        correct_text = opts[idx]
        if len(set(o.lower() for o in opts)) != len(opts):  # takroriy variantlar yaroqsiz
            continue
        rng.shuffle(opts)
        out.append(
            QuizQ(
                question=question[:300],
                options=[o[:100] for o in opts],
                correct=opts.index(correct_text),
                explanation=clean_text(str(q.get("explanation", "")))[:200],
            )
        )
    return out


async def make_quiz(
    ai: AIClient, material: str, n: int, media: Media | None = None, topic_only: bool = False
) -> list[QuizQ]:
    if topic_only:
        src = (
            f"TOPIC: {material.strip()[:500]}\nUse only well-established, standard textbook knowledge about this topic."
        )
    else:
        src = _material_block(material, media)
    data = await ai.structured(
        system=STUDY_SYSTEM,
        user=(
            f"Create exactly {n} multiple-choice quiz questions. Each has exactly 4 options and exactly one "
            "correct option; the wrong options must be plausible but clearly wrong to someone who knows the "
            f"topic. Vary the position of the correct option.\n\n{src}"
        ),
        tool_name="submit_quiz",
        description="Submit the quiz questions",
        schema=QUIZ_SCHEMA,
        max_tokens=min(8000, 350 * n + 1000),
    )
    quiz = sanitize_quiz(data.get("questions", []))
    if not quiz:
        raise ValueError("Quiz bo‘sh chiqdi")
    return quiz


# ------------------------------------------------------------------ himoya savollari

DEFENSE_SYSTEM = """You prepare a university student for the oral defence of a paper or presentation.
Write in {language}. Plain text only (no markdown symbols).
Base the questions on the paper's subject, topic and structure. Mix: definition questions, "why/how" questions and one or two tricky questions a strict examiner might ask. Give a short model answer (2-4 sentences) for each. Never invent statistics or named sources."""


async def make_defense(
    ai: AIClient, subject: str, topic: str, outline: str, lang: str | None, n: int = 10
) -> str:
    """lang=None bo‘lsa — mavzu qaysi tilda yozilgan bo‘lsa, shu tilda."""
    language = LANG_NAMES[lang] if lang else "the same language as the topic (Uzbek, Latin script, if unclear)"
    text = await ai.text(
        DEFENSE_SYSTEM.format(language=language),
        (
            (f"Subject: {subject}\n" if subject else "")
            + f"Topic: {topic}\n"
            + (f"Structure of the paper:\n{outline}\n" if outline else "")
            + f"\nWrite {n} questions the examiner may ask during the defence, each followed by a model answer. "
            "Format exactly like this, with a blank line between items:\n"
            "1. Question?\nJavob: answer\n"
        ),
        max_tokens=4500,
    )
    return clean_text(text)


# ------------------------------------------------------------------ tarjima

TRANSLATE_SYSTEM = """You are a professional translator. Translate the text into {language}.
Keep the meaning, tone, numbers, names and paragraph structure. Do not add or remove information, do not explain.
Plain text only. Return only the translation."""


def split_for_translation(text: str, limit: int = 3500) -> list[str]:
    """Matnni abzatslar chegarasida ~limit belgilik bo‘laklarga bo‘ladi."""
    chunks: list[str] = []
    cur = ""
    for para in re.split(r"\n\s*\n", text.strip()):
        para = para.strip()
        if not para:
            continue
        while len(para) > limit:  # juda uzun abzats — gap chegarasida kesamiz
            cut = para.rfind(". ", 0, limit)
            cut = cut + 1 if cut > limit // 2 else limit
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(para[:cut].strip())
            para = para[cut:].strip()
        if cur and len(cur) + len(para) + 2 > limit:
            chunks.append(cur)
            cur = para
        else:
            cur = f"{cur}\n\n{para}" if cur else para
    if cur:
        chunks.append(cur)
    return chunks


async def translate_text(ai: AIClient, text: str, lang: str) -> str:
    chunks = split_for_translation(text)
    if not chunks:
        raise ValueError("Tarjima qilinadigan matn yo‘q")
    system = TRANSLATE_SYSTEM.format(language=LANG_NAMES[lang])
    parts = await asyncio.gather(*[ai.text(system, c, max_tokens=min(8000, int(len(c) * 1.2) + 800)) for c in chunks])
    return "\n\n".join(clean_text(p) for p in parts)


# ------------------------------------------------------------------ adabiyotlar formati

REF_STYLES = {
    "gost": "GOST (Russian/Uzbek academic standard, GOST R 7.0.5): numbered list, author surname and initials first, "
    "title, city, publisher, year, pages",
    "apa": "APA 7th edition: alphabetical by first author's surname, (Year) in parentheses, italics are not available so "
    "write titles plainly",
    "mla": "MLA 9th edition: Author. Title. Publisher, Year.",
}

REFS_SYSTEM = """You format bibliographic references.
Reformat every reference the student gives into the requested style. Keep the same sources; never invent or guess missing data (authors, year, publisher, pages, DOI, URL): if something is missing, simply leave it out. Keep the original language of each source. One reference per line, no commentary, plain text."""


async def format_refs(ai: AIClient, raw: str, style: str) -> str:
    text = await ai.text(
        REFS_SYSTEM,
        f"Style: {REF_STYLES[style]}\n\nReferences:\n{raw.strip()[:6000]}",
        max_tokens=3000,
    )
    return clean_text(text)


# ------------------------------------------------------------------ masala / savol

SOLVE_SYSTEM = """You are a clear, accurate university tutor. The student sends a question or a problem as text, a photo, or a voice message.
Answer in the language the student used (if unclear, Uzbek, Latin script).
For a problem: solve it step by step, show the key formulas and calculations, and finish with a line "Javob: ...". Double-check arithmetic before writing it.
For a theory question: give a direct answer first, then a short explanation and an example.
If the photo or audio is unreadable, say exactly what is unclear and ask the student to resend.
Plain text only: no markdown symbols; write formulas in plain text (for example x^2, a/b, sqrt(x))."""


async def solve(ai: AIClient, text: str | None, media: Media | None = None) -> str:
    user = text.strip() if text and text.strip() else "Answer the question in the attached file."
    return clean_text(await ai.text(SOLVE_SYSTEM, user, max_tokens=5000, images=media))


# ------------------------------------------------------------------ tayyor ishni tahrirlash

EDIT_MODES = {
    "short": "Rewrite it SHORTER: about 60% of the length, keep every key point and the structure.",
    "long": "Rewrite it LONGER: about 150% of the length, add useful explanation and a concrete example where it fits; "
    "do not invent statistics, dates or quotations.",
    "simple": "Rewrite it SIMPLER: plain everyday words, short sentences, explain difficult terms briefly; keep the "
    "meaning and the length about the same.",
}

EDIT_SYSTEM = """You edit a section of a student's paper.
Write in the same language as the text. Plain text only (no markdown). Keep any line that starts with '##' exactly as it is (these are sub-headings), and keep lists as lines starting with '– '.
Return ONLY the rewritten text."""


async def _edit_text(ai: AIClient, text: str, mode: str) -> str:
    if not text.strip():
        return text
    words = max(60, len(text.split()))
    out = await ai.text(
        EDIT_SYSTEM,
        f"{EDIT_MODES[mode]}\n\nTEXT:\n{text}",
        max_tokens=min(8000, int(words * (2.4 if mode == "long" else 1.6) * 3.6) + 600),
    )
    return clean_text(out)


async def edit_content(ai: AIClient, kind: str, content, mode: str):
    """Hujjat bo‘limlarini parallel qayta yozadi. Sarlavhalar va adabiyotlar o‘zgarmaydi."""
    if mode not in EDIT_MODES:
        raise ValueError(f"Noma’lum rejim: {mode}")
    if isinstance(content, DocContent):
        tasks = [_edit_text(ai, content.intro, mode), _edit_text(ai, content.conclusion, mode)]
        tasks += [_edit_text(ai, c.body, mode) for c in content.chapters]
        res = await asyncio.gather(*tasks)
        return DocContent(
            title=content.title,
            intro=res[0],
            conclusion=res[1],
            chapters=[Section(c.heading, b) for c, b in zip(content.chapters, res[2:], strict=True)],
            references=list(content.references),
        )
    if isinstance(content, WrittenContent):
        res = await asyncio.gather(*[_edit_text(ai, s.body, mode) for s in content.sections])
        return WrittenContent(sections=[Section(s.heading, b) for s, b in zip(content.sections, res, strict=True)])
    if isinstance(content, DeckContent):
        raise ValueError("Taqdimot matnini tahrirlash qo‘llanmaydi")
    raise TypeError(type(content))
