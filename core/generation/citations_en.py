"""Hiển thị trích dẫn tiếng Việt bằng tiếng Anh, không dùng thư viện dịch.

"Khoản 1 Điều 35 Bộ luật Lao động số 45/2019/QH14"
  -> english_citation:   "Article 35.1, Labour Code No. 45/2019/QH14"
  -> bilingual_citation: "Article 35.1, Labour Code No. 45/2019/QH14 (Khoản 1 Điều 35 Bộ luật Lao động)"

Nhãn tiếng Việt luôn được giữ (trong ngoặc) vì đó là căn cứ chính thức; bản tiếng Anh chỉ để đọc hiểu.
Trích dẫn không nhận dạng được thì giữ nguyên.
"""
from __future__ import annotations

import re

# Tên văn bản hay gặp -> tên tiếng Anh thông dụng. Văn bản khác dùng loại văn bản + số hiệu.
KNOWN_TITLES: dict[str, str] = {
    "Bộ luật Lao động": "Labour Code",
    "Bộ luật Dân sự": "Civil Code",
    "Bộ luật Hình sự": "Criminal Code",
    "Luật Bảo hiểm xã hội": "Law on Social Insurance",
    "Luật Bảo hiểm y tế": "Law on Health Insurance",
    "Luật Việc làm": "Law on Employment",
    "Luật Thuế thu nhập cá nhân": "Law on Personal Income Tax",
    "Luật Thuế thu nhập doanh nghiệp": "Law on Corporate Income Tax",
    "Luật Quản lý thuế": "Law on Tax Administration",
    "Luật Công đoàn": "Law on Trade Unions",
    "Luật Dân số": "Law on Population",
}

DOC_KINDS: dict[str, str] = {
    "Hiến pháp": "Constitution",
    "Bộ luật": "Code",
    "Luật": "Law",
    "Nghị quyết": "Resolution",
    "Pháp lệnh": "Ordinance",
    "Nghị định": "Decree",
    "Quyết định": "Decision",
    "Thông tư liên tịch": "Joint Circular",
    "Thông tư": "Circular",
    "Công văn": "Official Letter",
}

_KIND_RE = "|".join(sorted(map(re.escape, DOC_KINDS), key=len, reverse=True))
_RE_ONE = re.compile(
    r"^(?:Điểm (?P<diem>\S+) )?(?:Khoản (?P<khoan>[\d, ]+?) )?Điều (?P<dieu>\S+) "
    r"(?P<title>.+?)(?: số (?P<so>\d{1,4}/\d{4}/\S+?))?(?P<rest> \(.*\))?$"
)
_RE_PARA = re.compile(r"^Đoạn (?P<n>\d+) tài liệu (?P<title>.+)$")


def _doc_parts(title: str, so: str | None) -> tuple[str, str]:
    """(tên tiếng Anh, tên tiếng Việt ngắn) của văn bản."""
    title = title.strip()
    num = f" No. {so}" if so else ""
    if title in KNOWN_TITLES:
        return KNOWN_TITLES[title] + num, title
    m = re.match(_KIND_RE, title)
    kind_vi = m.group(0) if m else ""
    kind_en = DOC_KINDS.get(kind_vi, "Document")
    short_vi = f"{kind_vi} số {so}" if kind_vi and so else title
    return f"{kind_en}{num}" if so else title, short_vi


def _one(citation: str) -> tuple[str, str] | None:
    """(tiếng Anh, tiếng Việt rút gọn) cho một trích dẫn, hoặc None nếu không nhận dạng được."""
    c = citation.strip()
    if m := _RE_PARA.match(c):
        return f"Paragraph {m['n']}, document {m['title']}", c
    m = _RE_ONE.match(c)
    if not m:
        return None
    doc_en, doc_vi = _doc_parts(m["title"], m["so"])
    khoans = [k.strip() for k in (m["khoan"] or "").split(",") if k.strip()]
    if khoans:
        art = ", ".join(f"{m['dieu']}.{k}" for k in khoans)
    else:
        art = m["dieu"]
    if m["diem"]:
        art += f"({m['diem']})"
    en = f"Article {art}, {doc_en}"
    vi_parts = [f"Điểm {m['diem']}" if m["diem"] else "", f"Khoản {m['khoan'].strip()}" if m["khoan"] else "",
                f"Điều {m['dieu']}", doc_vi]
    vi = " ".join(p for p in vi_parts if p)
    if m["rest"]:  # "(được sửa đổi, bổ sung bởi ...)" / "(điểm a khoản 1; toàn Điều)"
        rest = m["rest"].strip()[1:-1]
        if rest.startswith("được sửa đổi"):
            so2 = re.findall(r"\d{1,4}/\d{4}/\S+", rest)
            en += f" (as amended by {so2[-1].rstrip(')')})" if so2 else " (as amended)"
            rest = f"được sửa đổi bởi văn bản số {so2[-1].rstrip(')')}" if so2 else "được sửa đổi"
        vi += f" ({rest})"
    return en, vi


def _split(citation: str) -> list[str]:
    """Tách "A; B" nhưng không tách trong ngoặc ("Điều 35 ... (điểm a khoản 1; toàn Điều)")."""
    out, depth, start = [], 0, 0
    for i, ch in enumerate(citation):
        depth += (ch == "(") - (ch == ")")
        if depth == 0 and citation.startswith("; ", i):
            out.append(citation[start:i])
            start = i + 2
    out.append(citation[start:])
    return out


def english_citation(citation: str) -> str:
    parts = [_one(p) for p in _split(citation)]
    if not all(parts):
        return citation
    return "; ".join(p[0] for p in parts)  # type: ignore[index]


def bilingual_citation(citation: str) -> str:
    """Tiếng Anh kèm nhãn chính thức tiếng Việt trong ngoặc."""
    parts = [_one(p) for p in _split(citation)]
    if not all(parts):
        return citation
    return "; ".join(f"{en} ({vi})" for en, vi in parts)  # type: ignore[misc]
