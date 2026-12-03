"""DOCX yig‘ish: referat/mustaqil ish (titul + reja + matn + adabiyotlar) va mashq testi."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .document import DocContent
from .written import WrittenContent
from .labels import LABELS, TitleInfo
from .text_utils import split_blocks

FONT = "Times New Roman"


# ---------- umumiy yordamchilar ----------

def _apply_font(style, size: float, bold: bool | None = None) -> None:
    style.font.name = FONT
    style.font.size = Pt(size)
    style.font.color.rgb = RGBColor(0, 0, 0)
    if bold is not None:
        style.font.bold = bold
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        rfonts.attrib.pop(qn(f"w:{attr}"), None)
    for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
        rfonts.set(qn(f"w:{attr}"), FONT)


def _new_document() -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin, sec.right_margin = Cm(3.0), Cm(1.5)
    sec.top_margin = sec.bottom_margin = Cm(2.0)
    sec.different_first_page_header_footer = True  # titul varag‘ida raqam yo‘q

    _apply_font(doc.styles["Normal"], 14)
    for name, size in (("Heading 1", 14), ("Heading 2", 14)):
        st = doc.styles[name]
        _apply_font(st, size, bold=True)
        st.paragraph_format.space_before = Pt(12)
        st.paragraph_format.space_after = Pt(6)
        st.paragraph_format.keep_with_next = True
    doc.styles["Heading 1"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.styles["Heading 2"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT

    _add_page_number(sec.footer.paragraphs[0])
    return doc


def _add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def run_with(el):
        r = paragraph.add_run()
        r.font.name = FONT
        r.font.size = Pt(12)
        r._r.append(el)

    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run_with(begin)
    run_with(instr)
    run_with(sep)
    r = paragraph.add_run("1")
    r.font.name = FONT
    r.font.size = Pt(12)
    run_with(end)


def _line(doc, text: str = "", *, align=WD_ALIGN_PARAGRAPH.LEFT, bold=False, size=14, before=0, after=0, spacing=1.0):
    p = doc.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.space_before, pf.space_after, pf.line_spacing = Pt(before), Pt(after), spacing
    if text:
        r = p.add_run(text)
        r.bold = bold
        r.font.size = Pt(size)
    return p


def _body(doc, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.first_line_indent = Cm(1.25)
    pf.line_spacing = 1.5
    pf.space_after = Pt(0)
    p.add_run(text)


def _page_break(doc) -> None:
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def _render_blocks(doc, text: str) -> None:
    for b in split_blocks(text):
        if b.kind == "sub":
            doc.add_heading(b.text, level=2)
        else:
            _body(doc, b.text)


# ---------- referat / mustaqil ish ----------

def _title_page(doc, kind: str, lang: str, subject: str, topic: str, info: TitleInfo) -> None:
    L = LABELS[lang]
    _line(doc, L["ministry"], align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=13)
    if info.university:
        _line(doc, info.university.upper(), align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, before=10)

    _line(doc, L[kind], align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=28, before=150, after=24)
    _line(doc, f"{L['subject']}: {subject}", align=WD_ALIGN_PARAGRAPH.CENTER, size=15, after=8)
    _line(doc, f"{L['topic']}: {topic}", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=16, after=0)

    right = WD_ALIGN_PARAGRAPH.RIGHT
    first = True
    if info.student or info.group:
        who = ", ".join(x for x in (info.student, info.group) if x)
        _line(doc, f"{L['done_by']}: {who}", align=right, before=130 if first else 8)
        first = False
    if info.teacher:
        _line(doc, f"{L['checked_by']}: {info.teacher}", align=right, before=130 if first else 8)
        first = False
    if first:  # hech narsa kiritilmagan bo‘lsa ham joy qoldiramiz
        _line(doc, "", before=130)

    _line(doc, str(datetime.now().year), align=WD_ALIGN_PARAGRAPH.CENTER, before=110)
    _page_break(doc)


def build_document(
    path: Path,
    kind: str,
    lang: str,
    subject: str,
    topic: str,
    info: TitleInfo,
    content: DocContent,
) -> Path:
    L = LABELS[lang]
    doc = _new_document()
    _title_page(doc, kind, lang, subject, content.title or topic, info)

    # Reja
    doc.add_heading(L["plan"], level=1)
    plan_items = [L["intro"].capitalize()]
    plan_items += [f"{i}. {c.heading}" for i, c in enumerate(content.chapters, 1)]
    plan_items.append(L["conclusion"].capitalize())
    if content.references:
        plan_items.append(L["refs"].capitalize())
    for item in plan_items:
        p = _line(doc, item, spacing=1.5)
        p.paragraph_format.left_indent = Cm(1.0)
    _page_break(doc)

    # Kirish
    doc.add_heading(L["intro"], level=1)
    _render_blocks(doc, content.intro)

    # Asosiy bo‘limlar
    for i, ch in enumerate(content.chapters, 1):
        doc.add_heading(f"{i}. {ch.heading}", level=1)
        _render_blocks(doc, ch.body)

    # Xulosa
    doc.add_heading(L["conclusion"], level=1)
    _render_blocks(doc, content.conclusion)

    # Adabiyotlar
    if content.references:
        doc.add_heading(L["refs"], level=1)
        for i, ref in enumerate(content.references, 1):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.5
            p.paragraph_format.left_indent = Cm(1.0)
            p.paragraph_format.first_line_indent = Cm(-1.0)
            p.add_run(f"{i}. {ref}")

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path


# ---------- oraliq nazorat: yozma ish ----------

def build_written_docx(path: Path, lang: str, subject: str, topic: str, content: WrittenContent) -> Path:
    L = LABELS[lang]
    doc = _new_document()
    doc.sections[0].different_first_page_header_footer = False  # birinchi sahifada ham raqam bo‘lsin

    _line(doc, f"{L['subject']}: {subject}", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=14, after=4)
    _line(doc, f"{L['topic']}: {topic}", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=14, after=12)

    for i, sec in enumerate(content.sections, 1):
        doc.add_heading(f"{i}. {sec.heading}", level=2)
        _render_blocks(doc, sec.body)

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path


# ---------- konspekt / shpargalka / tarjima ----------

def _set_columns(section, count: int) -> None:
    sect_pr = section._sectPr
    cols = sect_pr.find(qn("w:cols"))
    if cols is None:
        cols = OxmlElement("w:cols")
        sect_pr.append(cols)
    cols.set(qn("w:num"), str(count))
    cols.set(qn("w:space"), "425")


def build_notes_docx(path: Path, title: str, sections: list, compact: bool = False) -> Path:
    """Konspekt (oddiy) yoki shpargalka (ixcham: 2 ustun, kichik shrift). sections: Section(heading, body)."""
    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    margin = Cm(1.2) if compact else Cm(2.0)
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = margin
    size = 10 if compact else 12
    _apply_font(doc.styles["Normal"], size)
    for name in ("Heading 1", "Heading 2"):
        st = doc.styles[name]
        _apply_font(st, size + (3 if name == "Heading 1" else 1), bold=True)
        st.paragraph_format.space_before = Pt(6 if compact else 12)
        st.paragraph_format.space_after = Pt(2 if compact else 4)
        st.paragraph_format.keep_with_next = True
    _add_page_number(sec.footer.paragraphs[0])

    h = doc.add_heading(title, level=1)
    h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if compact:  # sarlavha butun kenglikda, matn esa 2 ustunda
        _set_columns(doc.add_section(WD_SECTION.CONTINUOUS), 2)
    for s in sections:
        doc.add_heading(s.heading, level=2)
        for line in s.body.split("\n"):
            line = line.strip()
            if not line:
                continue
            p = doc.add_paragraph()
            p.paragraph_format.line_spacing = 1.0 if compact else 1.15
            p.paragraph_format.space_after = Pt(1 if compact else 3)
            if line.startswith("– "):
                p.paragraph_format.left_indent = Cm(0.5)
                p.paragraph_format.first_line_indent = Cm(-0.4)
            p.add_run(line)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path


def build_text_docx(path: Path, title: str, text: str) -> Path:
    """Oddiy matn hujjati (uzun tarjima va h.k. uchun)."""
    doc = _new_document()
    doc.sections[0].different_first_page_header_footer = False
    if title:
        _line(doc, title, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, after=10)
    _render_blocks(doc, text)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path
