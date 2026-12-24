"""Xuất câu trả lời ra PDF (reportlab) và DOCX (python-docx), kèm nguồn trích dẫn và lưu ý pháp lý."""
from __future__ import annotations

import io
import os
from datetime import datetime
from functools import lru_cache
from xml.sax.saxutils import escape

from apps.api.i18n import tr
from core.i18n_messages import msg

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


def _disclaimer(final: dict, lang: str) -> str:
    """Lưu ý pháp lý luôn có trong file xuất (giao diện chỉ hiện một dòng dưới ô nhập, không kèm từng câu trả lời)."""
    return final.get("disclaimer") or msg("disclaimer", lang)


def split_sources(final: dict) -> tuple[list[dict], list[dict]]:
    """(nguồn được trích, nguồn liên quan) — cùng cách tách với bảng nguồn trên web: nguồn có [n] trong câu trả lời,
    theo thứ tự xuất hiện. Câu trả lời mới đã được đánh số lại nên đây là [1]..[k]; câu trả lời cũ giữ số gốc."""
    from core.generation.verify_citations import cited_in_order

    sources = final.get("sources") or []
    by_n = {s.get("n"): s for s in sources}
    order = cited_in_order(final.get("answer", ""), max(by_n, default=0))
    order += [n for n in final.get("cited") or [] if n not in order]
    cited = [by_n[n] for n in order if n in by_n]
    seen = {s.get("n") for s in cited}
    return cited, [s for s in sources if s.get("n") not in seen]


def _source_line(s: dict) -> str:
    return f"[{s.get('n')}] {s.get('citation', '')} — {s.get('validity', '')}"


def _exported_at(lang: str) -> str:
    return tr("export.exportedAt", lang, time=f"{datetime.now():%d/%m/%Y %H:%M}")


def export_pdf(question: str, final: dict, lang: str = "vi") -> bytes:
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
                            bottomMargin=16 * mm, title=tr("export.docTitle", lang))
    story = [para(tr("export.heading", lang), h1), para(_exported_at(lang), small),
             Spacer(1, 6), para(tr("export.question", lang), h2), para(question), para(tr("export.answer", lang), h2),
             para(_clean_answer(final.get("answer", "")))]
    for key, group in zip(("export.sources", "export.relatedSources"), split_sources(final)):
        if not group:
            continue
        story.append(para(tr(key, lang), h2))
        for s in group:
            story.append(para(_source_line(s)))
            if s.get("url"):
                story.append(para(s["url"], small))
    story += [Spacer(1, 8), para(_disclaimer(final, lang), small)]
    doc.build(story)
    return buf.getvalue()


def export_docx(question: str, final: dict, lang: str = "vi") -> bytes:
    from docx import Document

    d = Document()
    d.add_heading(tr("export.heading", lang), level=1)
    d.add_paragraph(_exported_at(lang))
    d.add_heading(tr("export.question", lang), level=2)
    d.add_paragraph(question)
    d.add_heading(tr("export.answer", lang), level=2)
    for line in _clean_answer(final.get("answer", "")).split("\n"):
        d.add_paragraph(line)
    for key, group in zip(("export.sources", "export.relatedSources"), split_sources(final)):
        if not group:
            continue
        d.add_heading(tr(key, lang), level=2)
        for s in group:
            d.add_paragraph(_source_line(s) + (f" ({s['url']})" if s.get("url") else ""))
    d.add_paragraph().add_run(_disclaimer(final, lang)).italic = True
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()
