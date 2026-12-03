"""Buyurtmani fayl tayyor bo‘lguncha bajaradi (handlerlardan mustaqil, testlash oson)."""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Awaitable, Callable

from .ai import AIClient
from .generators.docx_builder import build_document, build_written_docx
from .generators.document import generate_document
from .generators.labels import DOC_TITLES, TitleInfo
from .generators.presentation import build_presentation, generate_deck
from .generators.text_utils import safe_filename
from .generators.written import generate_written

Progress = Callable[[str], Awaitable[None]]


def _status_text(code: str) -> str:
    if code == "plan":
        return "📝 Reja tuzilmoqda…"
    if code.startswith("write:"):
        return f"✍️ Matn yozilmoqda: {code.split(':', 1)[1]} bo‘lim tayyor"
    if code == "slides":
        return "🎞 Slaydlar tayyorlanmoqda…"
    if code == "build":
        return "📦 Fayl yig‘ilmoqda…"
    return code


async def produce_order(
    ai: AIClient,
    data: dict,
    out_dir: Path,
    progress: Progress | None = None,
) -> tuple[Path, str]:
    """data: kind, subject, topic, size, lang, titul/plan(ixtiyoriy). Qaytaradi: (fayl yo‘li, yuboriladigan nom)."""

    async def say(code: str) -> None:
        if progress:
            await progress(_status_text(code))

    kind = data["kind"]
    lang = data.get("lang", "uz")
    subject, topic = data["subject"], data["topic"]
    info = TitleInfo.parse(data.get("titul"))
    stem = f"{DOC_TITLES[kind]}_{safe_filename(topic)}"
    path = out_dir / f"{uuid.uuid4().hex}.tmp"

    if kind in ("referat", "mustaqil"):
        content = await generate_document(ai, kind, subject, topic, int(data["size"]), lang, progress=say)
        await say("build")
        path = build_document(path.with_suffix(".docx"), kind, lang, subject, topic, info, content)
        return path, f"{stem}.docx"

    if kind == "taqdimot":
        await say("slides")
        deck = await generate_deck(ai, subject, topic, int(data["size"]), lang)
        await say("build")
        path = build_presentation(path.with_suffix(".pptx"), lang, deck, info)
        return path, f"{stem}.pptx"

    if kind == "yozma":
        content = await generate_written(
            ai, subject, topic, data.get("plan") or [], int(data["size"]), lang, progress=say
        )
        await say("build")
        path = build_written_docx(path.with_suffix(".docx"), lang, subject, topic, content)
        return path, f"{stem}.docx"

    raise ValueError(f"Noma’lum buyurtma turi: {kind}")
