"""Trích metadata văn bản bằng quy tắc: số hiệu, loại, cơ quan ban hành, ngày ban hành, ngày hiệu lực.

Metadata lấy từ trang thuộc tính của vbpl.vn là nguồn chính; hàm ở đây dùng
để điền phần còn thiếu và kiểm tra chéo.

Ngày hiệu lực nhận các cách viết:
  "có hiệu lực (thi hành) (kể) từ ngày 01 tháng 02 năm 2021" / "... từ ngày 01/7/2025"
  "có hiệu lực (thi hành) (kể) từ ngày ký (ban hành)"          -> = ngày ban hành
  "có hiệu lực (thi hành) sau 45 ngày kể từ ngày ký (ban hành)" -> ngày ban hành + 45 ngày
Câu có chủ ngữ "<loại văn bản> này" được ưu tiên hơn câu nói về văn bản khác.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from core.models import DocType, Document
from core.text.normalize import normalize_unicode

SO_HIEU = r"\d{1,4}/\d{4}/[A-ZĐ0-9]+(?:-[A-ZĐ0-9]+)*"
RE_SO_HIEU = re.compile(r"\b(" + SO_HIEU + r")\b")
RE_SO_HIEU_LABEL = re.compile(r"(?:^|[\s|])(?:[Ss]ố|SỐ)\s*:\s*(" + SO_HIEU + r")")
RE_DATE_VN = re.compile(r"ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})", re.IGNORECASE)
RE_DATE_NUM = re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b")
RE_PLACE_DATE = re.compile(
    r"[A-ZĐ][^\n,|]{1,40},\s*ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})"
)

_HL = r"có hiệu lực(?:\s+thi hành)?"
_DATE_TAIL = (r"(?:(?P<d>\d{1,2})\s+tháng\s+(?P<m>\d{1,2})\s+năm\s+(?P<y>\d{4})"
              r"|(?P<d2>\d{1,2})[/.\-](?P<m2>\d{1,2})[/.\-](?P<y2>\d{4}))")
RE_EFFECTIVE = re.compile(
    _HL + r"(?:\s+kể)?\s+từ\s+ngày\s+" + _DATE_TAIL
    + r"|" + _HL + r"(?:\s+kể)?\s+từ\s+ngày\s+(?P<sign>ký|công bố|thông qua)"
    + r"|" + _HL + r"\s+sau\s+(?P<n>\d{1,3})\s+ngày,?\s+kể\s+từ\s+ngày\s+(?:ký|công bố)",
    re.IGNORECASE,
)

_TYPE_PATTERNS: list[tuple[re.Pattern[str], DocType]] = [
    (re.compile(r"^\s*HIẾN PHÁP\b", re.MULTILINE), DocType.HIEN_PHAP),
    (re.compile(r"^\s*BỘ LUẬT\b", re.MULTILINE), DocType.BO_LUAT),
    (re.compile(r"^\s*LUẬT\b", re.MULTILINE), DocType.LUAT),
    (re.compile(r"^\s*NGHỊ ĐỊNH\b", re.MULTILINE), DocType.NGHI_DINH),
    (re.compile(r"^\s*THÔNG TƯ\b", re.MULTILINE), DocType.THONG_TU),
    (re.compile(r"^\s*NGHỊ QUYẾT\b", re.MULTILINE), DocType.NGHI_QUYET),
    (re.compile(r"^\s*PHÁP LỆNH\b", re.MULTILINE), DocType.PHAP_LENH),
    (re.compile(r"^\s*QUYẾT ĐỊNH\b", re.MULTILINE), DocType.QUYET_DINH),
    (re.compile(r"^\s*CÔNG VĂN\b", re.MULTILINE), DocType.CONG_VAN),
]

# Hậu tố số hiệu -> loại văn bản. Thứ tự quan trọng: "UBTVQH" phải xét trước "QH".
_SUFFIX_TYPE: list[tuple[str, DocType]] = [
    (r"PL-UBTVQH\d*", DocType.PHAP_LENH), (r"NQ-UBTVQH\d*|UBTVQH\d*", DocType.NGHI_QUYET),
    (r"QH\d*", DocType.LUAT), (r"NĐ-CP", DocType.NGHI_DINH), (r"TTLT(?:-[A-ZĐ0-9]+)*", DocType.THONG_TU),
    (r"TT(?:-[A-ZĐ0-9]+)*", DocType.THONG_TU), (r"NQ(?:-[A-ZĐ0-9]+)*", DocType.NGHI_QUYET),
    (r"QĐ(?:-[A-ZĐa-z0-9]+)*", DocType.QUYET_DINH),
]

# Dòng tên cơ quan ở góc trái tiêu đề -> tên chuẩn. Xét theo thứ tự (cụ thể trước, chung sau).
_ISSUER_HEADER: list[tuple[str, str]] = [
    (r"ỦY BAN THƯỜNG VỤ QUỐC HỘI", "Ủy ban Thường vụ Quốc hội"),
    (r"QUỐC HỘI", "Quốc hội"),
    (r"THỦ TƯỚNG CHÍNH PHỦ", "Thủ tướng Chính phủ"),
    (r"CHÍNH PHỦ", "Chính phủ"),
    (r"BỘ LAO ĐỘNG\s*[-–]\s*THƯƠNG BINH VÀ XÃ HỘI", "Bộ Lao động - Thương binh và Xã hội"),
    (r"BỘ TÀI CHÍNH", "Bộ Tài chính"),
    (r"BỘ TƯ PHÁP", "Bộ Tư pháp"),
    (r"NGÂN HÀNG NHÀ NƯỚC(?: VIỆT NAM)?", "Ngân hàng Nhà nước Việt Nam"),
    (r"CHỦ TỊCH NƯỚC", "Chủ tịch nước"),
]
# Mã cơ quan trong số hiệu (dùng khi tiêu đề không có tên cơ quan, và cho Thông tư liên tịch).
_ISSUER_CODE = {
    "UBTVQH": "Ủy ban Thường vụ Quốc hội", "QH": "Quốc hội", "CP": "Chính phủ", "TTg": "Thủ tướng Chính phủ",
    "BTC": "Bộ Tài chính", "BLĐTBXH": "Bộ Lao động - Thương binh và Xã hội", "BTP": "Bộ Tư pháp",
    "BCA": "Bộ Công an", "BYT": "Bộ Y tế", "BGDĐT": "Bộ Giáo dục và Đào tạo", "NHNN": "Ngân hàng Nhà nước Việt Nam",
    "BKHĐT": "Bộ Kế hoạch và Đầu tư", "BNV": "Bộ Nội vụ", "BQP": "Bộ Quốc phòng", "CTN": "Chủ tịch nước",
}


def _mk_date(d: str, m: str, y: str) -> date | None:
    try:
        return date(int(y), int(m), int(d))
    except (TypeError, ValueError):
        return None


def _header_lines(head: str) -> list[str]:
    """Dòng tiêu đề; bảng markdown (bản HTML dùng bảng cho phần đầu) tách thành từng ô."""
    out: list[str] = []
    for line in head.splitlines():
        line = line.strip()
        if line.startswith("|"):
            out += [c.strip() for c in line.strip("|").split("|") if c.strip() and not set(c.strip()) <= set("-:")]
        elif line:
            out.append(line)
    return out


def guess_doc_type(text: str, so_hieu: str = "") -> DocType:
    """Loại văn bản: dòng tên loại viết hoa xuất hiện sớm nhất trong phần đầu; nếu không có thì theo số hiệu."""
    head = "\n".join(_header_lines(text[:3000]))
    best: tuple[int, DocType] | None = None
    for pat, t in _TYPE_PATTERNS:
        if (m := pat.search(head)) and (best is None or m.start() < best[0]):
            best = (m.start(), t)
    if best:
        return best[1]
    suffix = so_hieu.split("/", 2)[-1] if so_hieu.count("/") >= 2 else ""
    for pat, t in _SUFFIX_TYPE:
        if suffix and re.fullmatch(pat, suffix):
            return t
    return DocType.KHAC


def guess_issuer(text: str, so_hieu: str = "") -> str:
    """Cơ quan ban hành: dòng tên cơ quan ở đầu văn bản; Thông tư liên tịch ghép các cơ quan theo mã số hiệu."""
    suffix = so_hieu.split("/", 2)[-1] if so_hieu.count("/") >= 2 else ""
    codes = suffix.split("-")
    if codes and codes[0] == "TTLT" and len(codes) > 1:
        names = [_ISSUER_CODE.get(c, c) for c in codes[1:]]
        return ", ".join(names)
    for line in _header_lines(text[:1500])[:12]:
        if line.startswith(("CỘNG HÒA", "Độc lập")):
            continue
        for pat, name in _ISSUER_HEADER:
            if re.fullmatch(pat, line):
                return name
    for code in reversed(codes):
        code = re.sub(r"\d+$", "", code)
        if code in _ISSUER_CODE:
            return _ISSUER_CODE[code]
    return ""


def guess_effective_date(text: str, issued: date | None) -> date | None:
    """Ngày hiệu lực từ điều khoản thi hành (xem docstring module)."""
    cands: list[tuple[int, int, date]] = []
    for m in RE_EFFECTIVE.finditer(text):
        g = m.groupdict()
        if g["y"] or g["y2"]:
            when = _mk_date(g["d"] or g["d2"], g["m"] or g["m2"], g["y"] or g["y2"])
        elif g["sign"]:
            when = issued
        else:
            when = issued + timedelta(days=int(g["n"])) if issued else None
        if when is None:
            continue
        before = text[max(0, m.start() - 60):m.start()]
        about_this = 0 if re.search(r"\bnày\s*$", before) else 1
        cands.append((about_this, m.start(), when))
    return min(cands)[2] if cands else None


def extract_metadata(text: str, **overrides) -> Document:
    """Đoán metadata từ toàn văn. Tham số overrides (từ trang thuộc tính) luôn được ưu tiên."""
    text = normalize_unicode(text)
    head = text[:3000]
    so_hieu = ""
    if (m := RE_SO_HIEU_LABEL.search(head)) or (m := RE_SO_HIEU.search(head)):
        so_hieu = m.group(1)

    issued = None
    if m := (RE_PLACE_DATE.search(head) or RE_DATE_VN.search(head)):
        issued = _mk_date(*m.groups())
    if overrides.get("issued_date"):
        issued = overrides["issued_date"]

    effective = guess_effective_date(text, issued)
    doc_type = guess_doc_type(text, so_hieu)
    issuer = guess_issuer(text, so_hieu)
    title = ""
    # Dòng ngay sau tên loại văn bản là trích yếu, ví dụ "BỘ LUẬT\nLAO ĐỘNG".
    lines = _header_lines(head)
    for i, line in enumerate(lines):
        if line.upper() == doc_type.value.upper() and i + 1 < len(lines):
            title = f"{doc_type.value} {lines[i + 1].capitalize()}"
            break

    fields = {
        "doc_id": so_hieu, "title": title or doc_type.value, "doc_type": doc_type, "issuer": issuer,
        "issued_date": issued, "effective_date": effective,
    }
    fields.update({k: v for k, v in overrides.items() if v is not None})
    return Document(**fields)
