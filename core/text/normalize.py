"""Tiền xử lý tiếng Việt: chuẩn hóa Unicode, thống nhất kiểu bỏ dấu, tách từ.

Văn bản nguồn hay lẫn hai kiểu đặt dấu "hoà" (kiểu mới) và "hòa" (kiểu cũ).
Ta đưa tất cả về kiểu cũ (dấu nằm ở nguyên âm đầu của oa/oe/uy khi âm tiết
không có phụ âm cuối), là kiểu phổ biến trong văn bản pháp luật.
"""
from __future__ import annotations

import re
import unicodedata

# nguyên âm thứ hai mang dấu -> (nguyên âm đầu mang dấu, nguyên âm thứ hai không dấu)
_TONED = {
    "a": "àáảãạ", "e": "èéẻẽẹ", "y": "ỳýỷỹỵ",
    "o": "òóỏõọ", "u": "ùúủũụ",
}


def _build_tone_map() -> dict[str, str]:
    mapping: dict[str, str] = {}
    pairs = [("o", "a"), ("o", "e"), ("u", "y")]
    for first, second in pairs:
        for i, toned_second in enumerate(_TONED[second]):
            toned_first = _TONED[first][i]
            mapping[first + toned_second] = toned_first + second
            # chữ hoa ở đầu (Hoà -> Hòa đã được xử lý vì "H" không thuộc cặp)
            mapping[first.upper() + toned_second] = toned_first.upper() + second
            mapping[first.upper() + toned_second.upper()] = toned_first.upper() + second.upper()
    return mapping


_TONE_MAP = _build_tone_map()
_LETTER = "a-zA-ZàáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđĐ" \
          "ÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ"
# "qu" + y là trường hợp riêng (quý, quỳ): không đổi.
_TONE_RE = re.compile(
    r"(?<![qQ])(" + "|".join(sorted(map(re.escape, _TONE_MAP), key=len, reverse=True)) + r")(?![" + _LETTER + r"])"
)

# Khoảng trắng đặc biệt (NBSP, thin space, ideographic space...) -> dấu cách thường.
_SPACE_RE = re.compile(r"[ \t\u00a0\u2000-\u200a\u202f\u205f\u3000]+")
# Ký tự vô hình hay lẫn trong HTML xuất từ Word/vbpl.vn: xóa hẳn (không thay bằng dấu cách,
# vì chúng có thể nằm giữa một từ: "Đi\u200bều").
_INVISIBLE_RE = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
# Chữ "Đ" bị gõ nhầm bằng ký tự trông giống: Ð (U+00D0, eth Iceland), Ɖ (U+0189); "đ" nhầm ð (U+00F0).
_D_FIX = str.maketrans({"\u00d0": "Đ", "\u0189": "Đ", "\u00f0": "đ", "\u0256": "đ"})


def normalize_unicode(text: str) -> str:
    """NFC + sửa ký tự Đ giả + xóa ký tự vô hình + thống nhất kiểu đặt dấu + gom khoảng trắng."""
    text = unicodedata.normalize("NFC", text)
    text = text.translate(_D_FIX)
    text = _INVISIBLE_RE.sub("", text)
    text = _TONE_RE.sub(lambda m: _TONE_MAP[m.group(1)], text)
    text = _SPACE_RE.sub(" ", text)
    return text


def fold_for_match(text: str) -> str:
    """Dạng so khớp lỏng: chuẩn hóa, chữ thường, gom khoảng trắng, đồng nhất ngoặc kép."""
    text = normalize_unicode(text).lower()
    text = text.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    return re.sub(r"\s+", " ", text).strip()


# Giữ nguyên số hiệu (45/2019/QH14), số tiền (1.000.000), tỷ lệ (8%) thành một token.
_TOKEN_RE = re.compile(
    r"\d+/\d{4}/[A-ZĐa-zđ0-9\-]+"      # số hiệu văn bản
    r"|\d+(?:[.,]\d+)*%?"              # số, số tiền, tỷ lệ
    r"|[" + _LETTER + r"]+"
)


def simple_tokenize(text: str) -> list[str]:
    """Tách âm tiết đơn giản, không cần thư viện ngoài."""
    return [t.lower() for t in _TOKEN_RE.findall(normalize_unicode(text))]


_word_tokenize = None


def word_tokenize(text: str) -> list[str]:
    """Tách từ tiếng Việt (underthesea nếu có, nếu không thì tách âm tiết).

    Từ ghép được nối bằng "_" (người_lao_động) để BM25 và một số model embedding dùng.
    Số hiệu, con số được giữ nguyên.
    """
    global _word_tokenize
    if _word_tokenize is None:
        try:
            from underthesea import word_tokenize as uts  # type: ignore

            def _uts(t: str) -> list[str]:
                out: list[str] = []
                for w in uts(normalize_unicode(t)):
                    toks = simple_tokenize(w)
                    if toks:
                        out.append("_".join(toks))
                return out

            _word_tokenize = _uts
        except ImportError:  # pragma: no cover - phụ thuộc môi trường
            _word_tokenize = simple_tokenize
    return _word_tokenize(text)
