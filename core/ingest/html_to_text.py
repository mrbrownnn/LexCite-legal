"""Chuyển HTML văn bản (vbpl.vn, Công báo, vanban.chinhphu.vn) thành text mỗi đoạn một dòng; bảng thành markdown.

- vbpl.vn (Next.js): toàn văn nằm trong RSC payload `self.__next_f.push(...)` -> core/ingest/vbpl.py trích ra
  HTML toàn văn trước, rồi xử lý như HTML thường.
- Trang có khung nội dung đã biết (vanban.chinhphu.vn: `#block_detail`) chỉ lấy phần đó, bỏ menu/thời tiết...
- Bảng dàn trang (chứa bảng khác hoặc rất nhiều đoạn) không bị gộp thành một dòng markdown: giữ nguyên để
  lấy từng đoạn <p> bên trong; chỉ bảng "lá" (biểu thuế, bảng lương, header hai cột) thành markdown.
"""
from __future__ import annotations

from selectolax.lexbor import LexborHTMLParser as HTMLParser
from selectolax.lexbor import LexborNode as Node

from core.ingest import vbpl

BLOCK_TAGS = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "br", "tr"}
# Khung toàn văn của các trang chính thức, thử theo thứ tự khi không chỉ định content_selector.
CONTENT_SELECTORS = ("#block_detail", ".document-detail", "#toanvancontent", ".toanvancontent")
LAYOUT_TABLE_MIN_PARAS = 40


def _table_to_markdown(table: Node) -> str:
    rows: list[list[str]] = []
    for tr in table.css("tr"):
        cells = [" ".join(td.text(separator=" ").split()) for td in tr.css("td, th")]
        if any(cells):
            rows.append(cells)
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


def _is_layout_table(t: Node) -> bool:
    return "@@TABLE" in (t.text() or "") or len(t.css("p")) > LAYOUT_TABLE_MIN_PARAS


def html_to_text(html: str, content_selector: str | None = None) -> str:
    if vbpl.is_next_flight(html):
        body, _meta = vbpl.extract(html)
        if body:
            html = body
    tree = HTMLParser(html)
    for tag in tree.css("script, style, noscript"):
        tag.decompose()
    if content_selector:
        root = tree.css_first(content_selector)
    else:
        root = next((n for sel in CONTENT_SELECTORS if (n := tree.css_first(sel)) is not None), None)
        root = root or tree.body or tree.root
    if root is None:
        return ""

    # Thay bảng bằng placeholder markdown trước khi lấy text (bảng trong cùng trước, bỏ qua bảng dàn trang).
    tables: list[str] = []
    for t in reversed(root.css("table")):
        if _is_layout_table(t):
            continue
        md = _table_to_markdown(t)
        tables.append(md)
        placeholder = HTMLParser(f"<p>@@TABLE{len(tables) - 1}@@</p>").css_first("p")
        t.replace_with(placeholder)

    lines: list[str] = []
    for node in root.traverse(include_text=False):
        if node.tag in ("p", "h1", "h2", "h3", "h4", "h5", "h6", "li"):
            txt = " ".join(node.text(separator=" ").split())
            if txt:
                lines.append(txt)
    if not lines:  # HTML không dùng <p>: lấy text thô
        lines = [l.strip() for l in root.text(separator="\n").splitlines() if l.strip()]

    out: list[str] = []
    for line in lines:
        if line.startswith("@@TABLE") and line.endswith("@@"):
            out.append(tables[int(line[7:-2])])
        else:
            out.append(line)
    return "\n".join(out)
