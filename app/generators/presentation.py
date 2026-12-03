"""Taqdimot: slayd mazmunini Claude yozadi, python-pptx esa 16:9 PPTX qilib yig‘adi."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from ..ai import AIClient
from .labels import LABELS, LANG_NAMES, TitleInfo

INK = RGBColor(0x22, 0x2B, 0x38)
MUTED = RGBColor(0x6B, 0x77, 0x85)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT = "Calibri"


@dataclass(frozen=True)
class Theme:
    name: str  # tugmada ko‘rinadigan nom
    primary: RGBColor  # sarlavha/yakuniy slayd foni, yon chiziq
    accent: RGBColor  # ta’kid rangi (chiziq, markerlar)
    soft: RGBColor  # birinchi slayddagi ikkinchi darajali matn


THEMES: dict[str, Theme] = {
    "blue": Theme("🔵 Ko‘k", RGBColor(0x1F, 0x3A, 0x5F), RGBColor(0x2A, 0x9D, 0x8F), RGBColor(0xC9, 0xD6, 0xE3)),
    "green": Theme("🟢 Yashil", RGBColor(0x1B, 0x4D, 0x3E), RGBColor(0xE9, 0xA8, 0x20), RGBColor(0xCF, 0xE3, 0xDA)),
    "dark": Theme("⚫️ Qora", RGBColor(0x1E, 0x1F, 0x26), RGBColor(0xF2, 0x8F, 0x3B), RGBColor(0xC8, 0xCA, 0xD2)),
    "red": Theme("🔴 Qizil", RGBColor(0x6B, 0x1D, 0x2A), RGBColor(0xD9, 0xA4, 0x41), RGBColor(0xE8, 0xCF, 0xD3)),
    "purple": Theme("🟣 Binafsha", RGBColor(0x3D, 0x2C, 0x6B), RGBColor(0x29, 0xB6, 0xC9), RGBColor(0xD8, 0xD2, 0xEA)),
}
DEFAULT_THEME = "blue"


@dataclass
class Slide:
    title: str
    bullets: list[str]
    notes: str = ""


@dataclass
class DeckContent:
    title: str
    subtitle: str = ""
    slides: list[Slide] = field(default_factory=list)


DENSITY = {
    # bullets: punktlar soni, words: bitta punktdagi so‘zlar, notes: izohdagi gaplar, tok: slaydga token
    "low": {"bullets": "2-3", "max_bullets": 3, "words": 8, "notes": "1-2", "tok": 300,
            "style": "Very concise: short keyword-style phrases, lots of white space."},
    "mid": {"bullets": "3-5", "max_bullets": 5, "words": 14, "notes": "2-4", "tok": 450,
            "style": "Balanced: short phrases that each carry one clear idea."},
    "high": {"bullets": "5-7", "max_bullets": 7, "words": 22, "notes": "4-6", "tok": 750,
             "style": "Detailed: each bullet is an informative sentence with a definition, mechanism, "
                      "example, figure or comparison, so the slide can be studied without the speaker."},
}
DEFAULT_DENSITY = "mid"
MIN_CONTENT_SLIDES = 3


def slides_schema(density: str = DEFAULT_DENSITY) -> dict:
    d = DENSITY.get(density, DENSITY[DEFAULT_DENSITY])
    return {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "Presentation title"},
            "subtitle": {"type": "string", "description": "One short line under the title"},
            "slides": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "description": "Slide title, max 8 words"},
                        "bullets": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": f"{d['bullets']} bullet points, each at most {d['words']} words",
                        },
                        "notes": {
                            "type": "string",
                            "description": f"{d['notes']} sentences the speaker can say for this slide",
                        },
                    },
                    "required": ["title", "bullets", "notes"],
                },
            },
        },
        "required": ["title", "slides"],
    }


SLIDES_SCHEMA = slides_schema()

DECK_SYSTEM = """You design clear university presentations and write the speaker's script for them.
Write everything in {language}.
Rules: plain text only (no markdown). Each slide covers one idea.
Amount of text on slides: {style}
Never invent statistics, dates or quotations; use only well-established facts.
The speaker notes are what the student can read aloud for that slide, in a natural spoken style."""


def content_slide_count(total_slides: int) -> int:
    """Umumiy slaydlar sonidan mazmun slaydlari: titul, reja va yakuniy «rahmat» slaydlari ayriladi."""
    return max(MIN_CONTENT_SLIDES, total_slides - 3)


async def generate_deck(
    ai: AIClient,
    subject: str,
    topic: str,
    total_slides: int,
    lang: str,
    extra: str | None = None,
    density: str = DEFAULT_DENSITY,
) -> DeckContent:
    d = DENSITY.get(density, DENSITY[DEFAULT_DENSITY])
    n_content = content_slide_count(total_slides)
    extra_line = f"\nStudent's own requirements (follow them): {extra}" if extra else ""
    data = await ai.structured(
        system=DECK_SYSTEM.format(language=LANG_NAMES[lang], style=d["style"]),
        user=(
            f"Subject (course): {subject}\nTopic: {topic}{extra_line}\n\n"
            f"Create exactly {n_content} content slides in a logical order: start with the basic concepts, "
            "move to the main ideas, examples or applications, and make the LAST slide a summary of key "
            "conclusions. Do not create a title slide, an agenda slide or a thank-you slide.\n"
            f"Every slide must have {d['bullets']} bullets (each at most {d['words']} words) "
            f"and {d['notes']} sentences of speaker notes."
        ),
        tool_name="submit_slides",
        description="Submit the presentation slides",
        schema=slides_schema(density),
        max_tokens=min(16000, d["tok"] * n_content + 800),
    )
    slides = [
        Slide(
            s["title"].strip(),
            [b.strip() for b in s.get("bullets", []) if isinstance(b, str) and b.strip()][: d["max_bullets"] + 1],
            (s.get("notes") or "").strip(),
        )
        for s in data.get("slides", [])
        if isinstance(s, dict) and s.get("title")
    ]
    if not slides:
        raise ValueError("Slaydlar yaratilmadi")
    return DeckContent(title=(data.get("title") or topic).strip(), subtitle=(data.get("subtitle") or "").strip(), slides=slides)


# ---------- PPTX yig‘ish ----------

def _rect(slide, left, top, width, height, color):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def _textbox(slide, left, top, width, height, anchor=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.05)
    return tb, tf


def _style_run(run, size, color, bold=False):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color


def _bulletize(paragraph, color) -> None:
    pPr = paragraph._p.get_or_add_pPr()
    pPr.set("marL", "342900")
    pPr.set("indent", "-342900")
    clr = pPr.makeelement(qn("a:buClr"), {})
    srgb = clr.makeelement(qn("a:srgbClr"), {"val": str(color)})
    clr.append(srgb)
    pPr.append(clr)
    pPr.append(pPr.makeelement(qn("a:buChar"), {"char": "•"}))


def _title_slide(prs, deck: DeckContent, info: TitleInfo, lang: str, th: Theme) -> None:
    L = LABELS[lang]
    s = prs.slides.add_slide(prs.slide_layouts[6])
    W, H = prs.slide_width, prs.slide_height
    _rect(s, 0, 0, W, H, th.primary)
    _rect(s, Inches(0.9), Inches(2.55), Inches(1.2), Inches(0.09), th.accent)

    _, tf = _textbox(s, Inches(0.85), Inches(2.75), Inches(11.4), Inches(2.0))
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    size = 44 if len(deck.title) <= 45 else 36 if len(deck.title) <= 80 else 30
    _style_run(p.add_run(), size, WHITE, True)
    p.runs[0].text = deck.title

    if deck.subtitle:
        _, tf2 = _textbox(s, Inches(0.85), Inches(4.85), Inches(11.4), Inches(0.8))
        r = tf2.paragraphs[0].add_run()
        r.text = deck.subtitle
        _style_run(r, 20, th.soft)

    who = [x for x in (info.student, info.group) if x]
    lines = []
    if who:
        lines.append(f"{L['author']}: {', '.join(who)}")
    if info.teacher:
        lines.append(f"{L['checked_by']}: {info.teacher}")
    if info.university:
        lines.append(info.university)
    if lines:
        _, tf3 = _textbox(s, Inches(0.85), Inches(5.9), Inches(11.4), Inches(1.2))
        for i, line in enumerate(lines):
            p = tf3.paragraphs[0] if i == 0 else tf3.add_paragraph()
            r = p.add_run()
            r.text = line
            _style_run(r, 16, th.soft)


def _bullet_font(bullets: list[str]) -> tuple[int, int]:
    """Matn miqdoriga qarab (shrift o‘lchami, punktlar orasidagi bo‘shliq) — 4.8 dyuymli maydonga sig‘sin."""
    chars = sum(len(b) for b in bullets)
    n = len(bullets)
    if chars < 220 and n <= 4:
        return 28, 14
    if chars < 340 and n <= 5:
        return 24, 12
    if chars < 520 and n <= 6:
        return 21, 10
    if chars < 760:
        return 19, 8
    if chars < 1150:
        return 17, 6
    return 15, 4


def _content_slide(prs, title: str, bullets: list[str], notes: str, number: int, th: Theme) -> None:
    s = prs.slides.add_slide(prs.slide_layouts[6])
    W, H = prs.slide_width, prs.slide_height
    _rect(s, 0, 0, Inches(0.28), H, th.primary)

    _, tf = _textbox(s, Inches(0.8), Inches(0.45), Inches(11.7), Inches(1.1), anchor=MSO_ANCHOR.MIDDLE)
    r = tf.paragraphs[0].add_run()
    r.text = title
    _style_run(r, 32 if len(title) <= 40 else 26, th.primary, True)
    _rect(s, Inches(0.85), Inches(1.6), Inches(1.0), Inches(0.07), th.accent)

    size, gap = _bullet_font(bullets)
    _, bf = _textbox(s, Inches(0.85), Inches(1.95), Inches(11.5), Inches(4.8))
    bf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE  # zaxira: sig‘masa PowerPoint o‘zi kichraytiradi
    for i, b in enumerate(bullets):
        p = bf.paragraphs[0] if i == 0 else bf.add_paragraph()
        p.space_after = Pt(gap)
        p.line_spacing = 1.05
        r = p.add_run()
        r.text = b
        _style_run(r, size, INK)
        _bulletize(p, th.accent)

    _, nf = _textbox(s, W - Inches(1.2), H - Inches(0.6), Inches(0.9), Inches(0.4))
    nf.paragraphs[0].alignment = PP_ALIGN.RIGHT
    nr = nf.paragraphs[0].add_run()
    nr.text = str(number)
    _style_run(nr, 12, MUTED)

    if notes:
        s.notes_slide.notes_text_frame.text = notes


def _agenda_slide(prs, titles: list[str], lang: str, number: int, th: Theme) -> None:
    L = LABELS[lang]
    s = prs.slides.add_slide(prs.slide_layouts[6])
    W, H = prs.slide_width, prs.slide_height
    _rect(s, 0, 0, Inches(0.28), H, th.primary)
    _, tf = _textbox(s, Inches(0.8), Inches(0.45), Inches(11.7), Inches(1.1), anchor=MSO_ANCHOR.MIDDLE)
    r = tf.paragraphs[0].add_run()
    r.text = L["agenda"]
    _style_run(r, 32, th.primary, True)
    _rect(s, Inches(0.85), Inches(1.6), Inches(1.0), Inches(0.07), th.accent)

    shown = titles[:10]
    if len(titles) > 10:
        shown[-1] = shown[-1] + " …"
    cols = 2 if len(shown) > 4 else 1
    font = 22 if len(shown) <= 8 else 20
    per_col = (len(shown) + cols - 1) // cols
    for c in range(cols):
        _, bf = _textbox(s, Inches(0.85 + c * 6.0), Inches(2.0), Inches(5.7), Inches(4.7))
        chunk = shown[c * per_col : (c + 1) * per_col]
        for i, t in enumerate(chunk):
            idx = c * per_col + i + 1
            p = bf.paragraphs[0] if i == 0 else bf.add_paragraph()
            p.space_after = Pt(14)
            r1 = p.add_run()
            r1.text = f"{idx:02d}  "
            _style_run(r1, font, th.accent, True)
            r2 = p.add_run()
            r2.text = t
            _style_run(r2, font, INK)

    _, nf = _textbox(s, W - Inches(1.2), H - Inches(0.6), Inches(0.9), Inches(0.4))
    nf.paragraphs[0].alignment = PP_ALIGN.RIGHT
    nr = nf.paragraphs[0].add_run()
    nr.text = str(number)
    _style_run(nr, 12, MUTED)


def _thanks_slide(prs, lang: str, th: Theme) -> None:
    L = LABELS[lang]
    s = prs.slides.add_slide(prs.slide_layouts[6])
    W, H = prs.slide_width, prs.slide_height
    _rect(s, 0, 0, W, H, th.primary)
    _rect(s, Inches(0.9), Inches(3.05), Inches(1.2), Inches(0.09), th.accent)
    _, tf = _textbox(s, Inches(0.85), Inches(3.25), Inches(11.5), Inches(1.5))
    r = tf.paragraphs[0].add_run()
    r.text = L["thanks"]
    _style_run(r, 44, WHITE, True)


def build_presentation(
    path: Path, lang: str, deck: DeckContent, info: TitleInfo, theme: str = DEFAULT_THEME
) -> Path:
    th = THEMES.get(theme, THEMES[DEFAULT_THEME])
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    _title_slide(prs, deck, info, lang, th)
    _agenda_slide(prs, [s.title for s in deck.slides], lang, 2, th)
    for i, sl in enumerate(deck.slides, 3):
        _content_slide(prs, sl.title, sl.bullets, sl.notes, i, th)
    _thanks_slide(prs, lang, th)

    path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(path)
    return path
