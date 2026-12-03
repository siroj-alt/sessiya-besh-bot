"""Foydalanuvchi yuborgan fayllardan (PDF, DOCX, PPTX, TXT) matn ajratib olish."""
from __future__ import annotations

import io
import re

MAX_FILE_BYTES = 15 * 1024 * 1024
SUPPORTED = (".pdf", ".docx", ".pptx", ".txt", ".md")


class FileError(Exception):
    """Faylni o‘qib bo‘lmadi; matni foydalanuvchiga ko‘rsatiladi."""


def _norm(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - requirements.txt da bor
        raise FileError("PDF o‘qish moduli o‘rnatilmagan. DOCX yoki TXT yuboring.") from exc
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise FileError("PDF parol bilan himoyalangan.")
        pages = [(p.extract_text() or "") for p in reader.pages[:150]]
    except FileError:
        raise
    except Exception as exc:
        raise FileError("PDF faylni o‘qib bo‘lmadi.") from exc
    return "\n\n".join(pages)


def _docx(data: bytes) -> str:
    from docx import Document

    try:
        doc = Document(io.BytesIO(data))
    except Exception as exc:
        raise FileError("DOCX faylni o‘qib bo‘lmadi.") from exc
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join(c.text.strip() for c in row.cells))
    return "\n".join(parts)


def _pptx(data: bytes) -> str:
    from pptx import Presentation

    try:
        prs = Presentation(io.BytesIO(data))
    except Exception as exc:
        raise FileError("PPTX faylni o‘qib bo‘lmadi.") from exc
    parts = []
    for i, slide in enumerate(prs.slides, 1):
        parts.append(f"[Slayd {i}]")
        for shape in slide.shapes:
            if shape.has_text_frame:
                parts.append(shape.text_frame.text)
    return "\n".join(parts)


def extract_text(data: bytes, filename: str) -> str:
    """Fayl matnini qaytaradi. Matn topilmasa (masalan, skaner qilingan PDF) FileError."""
    name = (filename or "").lower()
    if len(data) > MAX_FILE_BYTES:
        raise FileError("Fayl juda katta (15 MB gacha).")
    if name.endswith(".pdf"):
        text = _pdf(data)
    elif name.endswith(".docx"):
        text = _docx(data)
    elif name.endswith(".pptx"):
        text = _pptx(data)
    elif name.endswith((".txt", ".md")):
        text = data.decode("utf-8", errors="replace")
    else:
        raise FileError("Qo‘llab-quvvatlanadigan formatlar: PDF, DOCX, PPTX, TXT.")
    text = _norm(text)
    if len(text) < 30:
        raise FileError("Fayldan matn topilmadi (skaner qilingan bo‘lishi mumkin). Sahifalarni rasm qilib yuboring.")
    return text
