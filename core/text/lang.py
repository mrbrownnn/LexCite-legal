"""Nhận diện ngôn ngữ câu hỏi (vi / en) bằng heuristic, không dùng thư viện ngoài.

Chỉ cần phân biệt tiếng Việt với tiếng Anh: tiếng Việt có dấu thì nhận ra ngay; không dấu thì dựa vào
tỷ lệ từ chức năng tiếng Anh so với âm tiết tiếng Việt không dấu thường gặp. Không chắc -> "vi".
"""
from __future__ import annotations

import re

_VI_CHARS = re.compile(r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]",
                       re.IGNORECASE)
_WORD = re.compile(r"[a-zA-Z]+")
EN_WORDS = frozenset([
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "am", "do", "does", "did", "what", "which", "who",
    "whom", "whose", "when", "where", "why", "how", "i", "my", "me", "you", "your", "we", "our", "they", "their",
    "he", "she", "his", "her", "it", "its", "of", "to", "for", "in", "on", "at", "by", "with", "from", "if",
    "can", "could", "should", "would", "will", "must", "may", "much", "many", "any", "there", "this", "that",
    "these", "those", "and", "or", "not", "no", "yes", "have", "has", "had", "about", "after", "before", "than",
    "per", "under", "over", "doesn't", "don't", "isn't", "get", "paid", "work", "job",
])
# Âm tiết tiếng Việt không dấu hay gặp trong câu hỏi pháp lý (người dùng gõ không dấu).
VI_PLAIN = frozenset([
    "khong", "co", "duoc", "bao", "nhieu", "thi", "la", "cua", "nguoi", "lao", "dong", "luong", "thue", "viec",
    "hop", "nghi", "phai", "toi", "minh", "ban", "gi", "nao", "sao", "nhu", "cho", "voi", "trong", "ngay",
    "thang", "nam", "muc", "phi", "tien", "dieu", "khoan", "luat", "dinh", "thong", "tu", "chi", "cong", "ty",
    "doanh", "nghiep", "hiem", "xa", "hoi", "ca", "nhan", "thu", "nhap", "tro", "cap",
])


_EN_QUESTION = re.compile(
    r"^\s*(?:(?:what|how|when|where|why|which|who)\s+(?:is|are|does|do|can|must|should|many|much|long)"
    r"|(?:can|may|must|should|do|does)\s+(?:i|we|the|an?|my)|(?:explain|summarize)\s+(?:article|the))\b",
    re.IGNORECASE,
)
_EN_LEGAL = frozenset(
    [
        "hello",
        "hi",
        "thanks",
        "article",
        "clause",
        "decree",
        "circular",
        "overtime",
        "leave",
        "salary",
        "wage",
        "wages",
        "tax",
        "notice",
        "severance",
        "probation",
        "contract",
        "employment",
        "resignation",
        "dismissal",
        "maternity",
        "insurance",
        "pension",
        "compensation",
        "termination",
        "holiday",
        "holidays",
    ]
)


def detect_lang(text: str, fallback: str = "vi") -> str:
    """ "vi" | "en"."""
    if not text or not text.strip():
        return fallback
    # English questions often quote an official Vietnamese title verbatim.
    if _EN_QUESTION.match(text):
        return "en"
    if len(_VI_CHARS.findall(text)) >= 2:
        return "vi"
    words = [w.lower() for w in _WORD.findall(text)]
    if not words:
        return fallback
    en = sum(w in EN_WORDS for w in words)
    vi = sum(w in VI_PLAIN for w in words)
    if en >= 1 and en >= vi:
        return "en"
    if vi == 0 and (len(words) >= 3 or _EN_LEGAL.intersection(words)) and not _VI_CHARS.search(text):
        return "en"
    return "vi" if vi or _VI_CHARS.search(text) else fallback
