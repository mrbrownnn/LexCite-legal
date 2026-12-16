"""Xuất câu trả lời ra PDF (reportlab) và DOCX (python-docx), kèm nguồn trích dẫn và lưu ý pháp lý."""
from __future__ import annotations

import io
import os
from datetime import datetime
from functools import lru_cache
from xml.sax.saxutils import escape

FONT_CANDIDATES = [
    os.getenv("PDF_FONT_PATH", ""),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
]


@lru_cache
def _pdf_font() -> str:
    """Font có dấu tiếng Việt; không có thì dùng Helvetica (mất dấu nhưng vẫn xuất được)."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    for path in FONT_CANDIDATES:
        if path and os.path.exists(path):
            try:
                pdfmetrics.registerFont(TTFont("VNFont", path))
                return "VNFont"
            except Exception:  # noqa: BLE001, S112 - thử font tiếp theo
                continue
    return "Helvetica"


def _clean_answer(text: str) -> str:
    return text.replace("**", "")


def export_pdf(question: str, final: dict) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    font = _pdf_font()
    base = ParagraphStyle("base", fontName=font, fontSize=10.5, leading=15)
    h1 = ParagraphStyle("h1", parent=base, fontSize=15, leading=20, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=base, fontSize=12, leading=17, spaceBefore=8, spaceAfter=4)
    small = ParagraphStyle("small", parent=base, fontSize=8.5, leading=12)

    def para(text: str, style=base):
        return Paragraph(escape(text).replace("\n", "<br/>"), style)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title="Câu trả lời pháp luật")
    story = [para("Hỏi đáp pháp luật", h1), para(f"Xuất lúc {datetime.now():%d/%m/%Y %H:%M}", small),
             Spacer(1, 6), para("Câu hỏi", h2), para(question), para("Trả lời", h2),
             para(_clean_answer(final.get("answer", "")))]
    sources = final.get("sources") or []
    if sources:
        story.append(para("Nguồn trích dẫn", h2))
        for s in sources:
            story.append(para(f"[{s.get('n')}] {s.get('citation', '')} — {s.get('validity', '')}"))
            if s.get("url"):
                story.append(para(s["url"], small))
    if final.get("disclaimer"):
        story += [Spacer(1, 8), para(final["disclaimer"], small)]
    doc.build(story)
    return buf.getvalue()


def export_docx(question: str, final: dict) -> bytes:
    from docx import Document

    d = Document()
    d.add_heading("Hỏi đáp pháp luật", level=1)
    d.add_paragraph(f"Xuất lúc {datetime.now():%d/%m/%Y %H:%M}")
    d.add_heading("Câu hỏi", level=2)
    d.add_paragraph(question)
    d.add_heading("Trả lời", level=2)
    for line in _clean_answer(final.get("answer", "")).split("\n"):
        d.add_paragraph(line)
    sources = final.get("sources") or []
    if sources:
        d.add_heading("Nguồn trích dẫn", level=2)
        for s in sources:
            d.add_paragraph(f"[{s.get('n')}] {s.get('citation', '')} — {s.get('validity', '')}"
                            + (f" ({s['url']})" if s.get("url") else ""))
    if final.get("disclaimer"):
        d.add_paragraph().add_run(final["disclaimer"]).italic = True
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()
