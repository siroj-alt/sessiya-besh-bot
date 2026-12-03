from __future__ import annotations

import re
from dataclasses import dataclass


def clean_text(text: str) -> str:
    """Model ba’zan qoldiradigan markdown belgilarini olib tashlaydi."""
    text = text.replace("\r\n", "\n")
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = text.replace("`", "")
    text = re.sub(r"^[ \t]*[*•]\s+", "– ", text, flags=re.MULTILINE)
    text = re.sub(r"^[ \t]*-\s+", "– ", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


@dataclass
class Block:
    kind: str  # "sub" (kichik sarlavha) | "p" (oddiy abzats)
    text: str


def split_blocks(text: str) -> list[Block]:
    """Matnni sarlavha (## ...) va abzatslarga ajratadi."""
    blocks: list[Block] = []
    for raw in re.split(r"\n\s*\n", clean_text(text)):
        raw = raw.strip()
        if not raw:
            continue
        lines = raw.split("\n")
        # Abzats boshida sarlavha qatori bo‘lishi mumkin
        while lines and re.match(r"^#{1,6}\s+", lines[0]):
            blocks.append(Block("sub", re.sub(r"^#{1,6}\s+", "", lines[0]).strip()))
            lines = lines[1:]
        buf: list[str] = []
        for ln in (x.strip() for x in lines):
            if not ln:
                continue
            if ln.startswith("– "):  # ro‘yxat bandi — alohida abzats
                if buf:
                    blocks.append(Block("p", " ".join(buf)))
                    buf = []
                blocks.append(Block("p", ln))
            else:
                buf.append(ln)
        if buf:
            blocks.append(Block("p", " ".join(buf)))
    return blocks


def safe_filename(text: str, limit: int = 40) -> str:
    """Fayl nomi uchun xavfsiz qism: harf, raqam, bo‘sh joy, nuqta, pastki chiziq va tire."""
    cleaned = re.sub(r"[^\w\s.-]", "", text, flags=re.UNICODE)
    cleaned = re.sub(r"\s+", "_", cleaned).strip("._-")
    return cleaned[:limit] or "ish"
