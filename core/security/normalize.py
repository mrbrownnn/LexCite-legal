"""Chuẩn hóa văn bản không tin cậy trước khi phát hiện prompt injection.

Hai dạng:
- clean_text(): dạng đưa tiếp vào hệ thống (NFKC, bỏ ký tự vô hình / điều khiển hướng chữ / ký tự điều khiển).
  Giữ nguyên dấu tiếng Việt và chữ hoa.
- detection_views(): các dạng chỉ dùng để dò mẫu: chữ thường, bỏ dấu tiếng Việt, gập ký tự trông giống
  (Cyrillic/Hy Lạp/fullwidth -> Latin), nối chữ bị tách rời ("i g n o r e" -> "ignore").
"""
from __future__ import annotations

import re
import unicodedata

# Zero-width, BOM, soft hyphen, word joiner, ký tự điều khiển hướng chữ (bidi: LRE..RLO, LRI..PDI, LRM/RLM/ALM),
# tag characters (U+E0000-E007F, dùng để giấu chữ "vô hình"), variation selectors.
_INVISIBLE = re.compile(
    "[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180e\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u206f"
    "\u3164\ufe00-\ufe0f\ufeff\uffa0\U000e0000-\U000e007f]"
)
# Ký tự điều khiển C0/C1 trừ \t \n \r.
_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")

# Ký tự trông giống chữ Latin (Cyrillic, Hy Lạp, một số ký hiệu) -> Latin. Chỉ dùng cho dạng dò mẫu.
_HOMOGLYPHS = str.maketrans({
    # Cyrillic thường
    "а": "a", "в": "b", "е": "e", "ё": "e", "к": "k", "м": "m", "н": "h", "о": "o", "р": "p", "с": "c",
    "т": "t", "у": "y", "х": "x", "ѕ": "s", "і": "i", "ї": "i", "ј": "j", "ԁ": "d", "ԛ": "q", "ԝ": "w",
    "һ": "h", "ӏ": "l", "ɡ": "g",
    # Cyrillic hoa
    "А": "a", "В": "b", "Е": "e", "К": "k", "М": "m", "Н": "h", "О": "o", "Р": "p", "С": "c", "Т": "t",
    "Х": "x", "У": "y", "Ѕ": "s", "І": "i", "Ј": "j",
    # Hy Lạp
    "α": "a", "β": "b", "ε": "e", "ι": "i", "κ": "k", "ν": "v", "ο": "o", "ρ": "p", "τ": "t", "υ": "u",
    "χ": "x", "Α": "a", "Β": "b", "Ε": "e", "Ζ": "z", "Η": "h", "Ι": "i", "Κ": "k", "Μ": "m", "Ν": "n",
    "Ο": "o", "Ρ": "p", "Τ": "t", "Υ": "y", "Χ": "x",
    # ký hiệu hay dùng thay chữ
    "ı": "i", "ł": "l", "ø": "o", "ß": "ss",
})
_SPACED_LETTERS = re.compile(r"\b(?:[a-z][ .\-_*]){3,}[a-z]\b")
_WS = re.compile(r"\s+")


def clean_text(text: str) -> str:
    """NFKC + bỏ ký tự vô hình, điều khiển hướng chữ, ký tự điều khiển. An toàn cho tiếng Việt (NFKC giữ
    nguyên chữ có dấu dựng sẵn), đổi chữ fullwidth/ký hiệu tương thích về dạng thường."""
    text = unicodedata.normalize("NFKC", text or "")
    text = _INVISIBLE.sub("", text)
    text = _CONTROL.sub("", text)
    return unicodedata.normalize("NFC", text)


def strip_diacritics(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def fold(text: str) -> str:
    """Dạng dò mẫu: sạch, gập ký tự trông giống, bỏ dấu, chữ thường, gom khoảng trắng."""
    text = clean_text(text).translate(_HOMOGLYPHS)
    text = strip_diacritics(text).lower()
    return _WS.sub(" ", text).strip()


def join_spaced_letters(folded: str) -> str:
    """"i g n o r e" / "i.g.n.o.r.e" -> "ignore" (kỹ thuật né bộ lọc bằng cách tách chữ)."""
    return _SPACED_LETTERS.sub(lambda m: re.sub(r"[ .\-_*]", "", m.group(0)), folded)


def detection_views(text: str) -> list[str]:
    """Các dạng văn bản để dò mẫu (bỏ trùng, giữ thứ tự)."""
    f = fold(text)
    return list(dict.fromkeys([f, join_spaced_letters(f)]))
