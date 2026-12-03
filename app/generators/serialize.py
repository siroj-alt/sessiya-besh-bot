"""Tayyor ish mazmunini JSON ko‘rinishiga o‘tkazadi va qaytaradi (bazada saqlash: "Mening ishlarim", tahrirlash)."""
from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .document import DocContent, Section
from .presentation import DeckContent, Slide
from .written import WrittenContent


def to_dict(kind: str, content: Any) -> dict:
    return asdict(content)


def from_dict(kind: str, d: dict):
    if kind in ("referat", "mustaqil"):
        return DocContent(
            title=d.get("title", ""),
            chapters=[Section(**c) for c in d.get("chapters", [])],
            intro=d.get("intro", ""),
            conclusion=d.get("conclusion", ""),
            references=list(d.get("references", [])),
        )
    if kind == "yozma":
        return WrittenContent(sections=[Section(**c) for c in d.get("sections", [])])
    if kind == "taqdimot":
        return DeckContent(
            title=d.get("title", ""),
            subtitle=d.get("subtitle", ""),
            slides=[Slide(**s) for s in d.get("slides", [])],
        )
    raise ValueError(f"Noma’lum tur: {kind}")
