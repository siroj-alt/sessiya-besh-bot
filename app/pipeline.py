"""Buyurtmani fayl tayyor bo‘lguncha bajaradi (handlerlardan mustaqil, testlash oson).

Ish ikki bosqichli: 1) AI mazmunni yozadi (content), 2) mazmundan fayl yig‘iladi (render).
Mazmun bazada saqlanadi, shuning uchun faylni AI ishlatmasdan qayta yig‘ish mumkin
("Mening ishlarim", taqdimot dizayni almashtirish)."""
from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable

from .ai import AIClient
from .generators.docx_builder import build_document, build_written_docx
from .generators.document import generate_document
from .generators.labels import DOC_TITLES, TitleInfo
from .generators.presentation import DEFAULT_THEME, THEMES, build_presentation, generate_deck
from .generators.serialize import from_dict, to_dict
from .generators.study import edit_content
from .generators.text_utils import safe_filename
from .generators.written import generate_written

Progress = Callable[[str], Awaitable[None]]


@dataclass
class Built:
    path: Path
    filename: str
    content: dict  # JSON ko‘rinishidagi mazmun (bazada saqlanadi)


def _status_text(code: str) -> str:
    if code == "plan":
        return "📝 Reja tuzilmoqda…"
    if code.startswith("write:"):
        return f"✍️ Matn yozilmoqda: {code.split(':', 1)[1]} bo‘lim tayyor"
    if code == "slides":
        return "🎞 Slaydlar tayyorlanmoqda…"
    if code == "build":
        return "📦 Fayl yig‘ilmoqda…"
    if code == "edit":
        return "✏️ Matn qayta yozilmoqda…"
    return code


def _stem(data: dict) -> str:
    return f"{DOC_TITLES[data['kind']]}_{safe_filename(data['topic'])}"


def render_order(data: dict, content: dict, out_dir: Path) -> tuple[Path, str]:
    """Saqlangan mazmundan fayl yig‘adi (AI shart emas). data: kind, subject, topic, lang, titul, theme."""
    kind = data["kind"]
    lang = data.get("lang", "uz")
    subject, topic = data["subject"], data["topic"]
    obj = from_dict(kind, content)
    path = out_dir / f"{uuid.uuid4().hex}.tmp"
    if kind in ("referat", "mustaqil"):
        info = TitleInfo.parse(data.get("titul"))
        return build_document(path.with_suffix(".docx"), kind, lang, subject, topic, info, obj), f"{_stem(data)}.docx"
    if kind == "taqdimot":
        info = TitleInfo.parse(data.get("titul"))
        theme = data.get("theme") if data.get("theme") in THEMES else DEFAULT_THEME
        return build_presentation(path.with_suffix(".pptx"), lang, obj, info, theme), f"{_stem(data)}.pptx"
    if kind == "yozma":
        return build_written_docx(path.with_suffix(".docx"), lang, subject, topic, obj), f"{_stem(data)}.docx"
    raise ValueError(f"Noma’lum buyurtma turi: {kind}")


async def produce_order(
    ai: AIClient,
    data: dict,
    out_dir: Path,
    progress: Progress | None = None,
) -> Built:
    """data: kind, subject, topic, size, lang, titul/plan/theme/density (ixtiyoriy)."""

    async def say(code: str) -> None:
        if progress:
            await progress(_status_text(code))

    kind = data["kind"]
    lang = data.get("lang", "uz")
    subject, topic = data["subject"], data["topic"]

    if kind in ("referat", "mustaqil"):
        content = await generate_document(ai, kind, subject, topic, int(data["size"]), lang, progress=say)
    elif kind == "taqdimot":
        await say("slides")
        content = await generate_deck(
            ai, subject, topic, int(data["size"]), lang, density=data.get("density") or "mid"
        )
    elif kind == "yozma":
        content = await generate_written(
            ai, subject, topic, data.get("plan") or [], int(data["size"]), lang, progress=say
        )
    else:
        raise ValueError(f"Noma’lum buyurtma turi: {kind}")

    await say("build")
    d = to_dict(kind, content)
    path, filename = await asyncio.to_thread(render_order, data, d, out_dir)
    return Built(path, filename, d)


async def edit_order(
    ai: AIClient, data: dict, content: dict, mode: str, out_dir: Path, progress: Progress | None = None
) -> Built:
    """Tayyor ishning matnini qayta yozadi (short | long | simple) va yangi fayl yig‘adi."""
    if progress:
        await progress(_status_text("edit"))
    new = await edit_content(ai, data["kind"], from_dict(data["kind"], content), mode)
    d = to_dict(data["kind"], new)
    path, filename = await asyncio.to_thread(render_order, data, d, out_dir)
    return Built(path, filename, d)
