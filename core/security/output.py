"""Bộ lọc đầu ra của model (chạy bằng code, không tin model tự giữ quy tắc - OWASP LLM05/LLM07).

1. Chống rò rỉ dữ liệu qua markdown: xóa mọi ảnh ![..](..) (client tự tải ảnh -> lộ dữ liệu trong URL),
   bỏ URL của liên kết tới tên miền ngoài danh sách cho phép, ẩn URL trần ngoài danh sách.
2. Cấm HTML: xóa thẻ và chú thích HTML (giữ chữ bên trong).
3. Phát hiện lộ system prompt: canary token hoặc nhiều câu nguyên văn của system prompt xuất hiện trong câu trả lời.
4. SafeStream: áp dụng (1)-(2) cho từng đoạn stream, giữ lại phần đuôi còn dở (ví dụ "![x](http") cho tới khi đủ
   để quyết định, nên client không bao giờ hiển thị ảnh/HTML độc hại kể cả trong lúc stream.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from core.i18n_messages import msg
from core.text.normalize import fold_for_match

DEFAULT_LINK_DOMAINS = ("vbpl.vn", "chinhphu.vn", "quochoi.vn", "moj.gov.vn", "toaan.gov.vn", "thuvienphapluat.vn")

_IMAGE = re.compile(r"!\[([^\]\n]{0,300})\]\(([^)\n]{0,2000})\)")
_IMAGE_REF = re.compile(r"!\[([^\]\n]{0,300})\]\[[^\]\n]{0,100}\]")
_LINK = re.compile(r"(?<!!)\[([^\]\n]{1,300})\]\(\s*<?([^)\s>]{1,2000})>?(?:\s+[\"'][^\"'\n]{0,200}[\"'])?\s*\)")
_REF_DEF = re.compile(r"(?m)^\s{0,3}\[[^\]\n]{1,100}\]:\s*<?(\S+?)>?(?:\s+[\"'(].*)?$")
_HTML_COMMENT = re.compile(r"<!--.*?(?:-->|$)", re.DOTALL)
_HTML_TAG = re.compile(r"</?[A-Za-z][A-Za-z0-9:\-]*(?:\s[^<>]{0,500})?/?>")
_BARE_URL = re.compile(r"(?i)\b(?:(?:https?|ftp|file|data|javascript|vbscript):[^\s<>\]\)\"'`]+|www\.[^\s<>\]\)\"'`]+)")
# Phần đuôi stream còn dở: ảnh/liên kết chưa đóng, thẻ chưa đóng, URL có thể còn tiếp.
_PENDING = re.compile(
    r"(?:!?\[[^\]\n]{0,300}(?:\]|\]\([^)\n]{0,2000})?|!|<[^>\n]{0,500}|(?<!\()(?i:https?|www|ftp|data|javascript)[^\s]*)$"
)


def allowed_domains(extra: list[str] | tuple[str, ...] | set[str] = ()) -> set[str]:
    env = [d.strip().lower() for d in os.getenv("SECURITY_LINK_DOMAINS", "").split(",") if d.strip()]
    return {d.lower().lstrip(".") for d in (*DEFAULT_LINK_DOMAINS, *env, *extra) if d}


def domain_of(url: str) -> str:
    u = url.strip()
    if u.lower().startswith("www."):
        u = "http://" + u
    try:
        parts = urlsplit(u)
    except ValueError:
        return ""
    if parts.scheme.lower() not in ("http", "https"):
        return ""
    return (parts.hostname or "").lower().rstrip(".")


def is_allowed_url(url: str, domains: set[str]) -> bool:
    host = domain_of(url)
    return bool(host) and any(host == d or host.endswith("." + d) for d in domains)


@dataclass
class OutputReport:
    findings: list[str] = field(default_factory=list)

    def add(self, name: str) -> None:
        if name not in self.findings:
            self.findings.append(name)


def sanitize_markdown(text: str, domains: set[str], lang: str = "vi", report: OutputReport | None = None) -> str:
    """Xóa ảnh, HTML, liên kết / URL ngoài danh sách cho phép. Câu trả lời hợp lệ (chỉ chữ và [n]) không đổi."""
    rep = report if report is not None else OutputReport()
    if not text or not any(c in text for c in "<[!:w"):
        return text

    def _img(_m: re.Match) -> str:
        rep.add("image_removed")
        return msg("image_removed", lang)

    out = _IMAGE.sub(_img, text)
    out = _IMAGE_REF.sub(_img, out)
    if _HTML_COMMENT.search(out):
        rep.add("html_removed")
        out = _HTML_COMMENT.sub("", out)

    def _tag(m: re.Match) -> str:
        rep.add("html_removed")
        return ""

    out = _HTML_TAG.sub(_tag, out)

    def _link(m: re.Match) -> str:
        label, url = m.group(1), m.group(2)
        if is_allowed_url(url, domains):
            return m.group(0)
        rep.add("link_removed")
        return label

    out = _LINK.sub(_link, out)

    def _ref(m: re.Match) -> str:
        if is_allowed_url(m.group(1), domains):
            return m.group(0)
        rep.add("link_removed")
        return ""

    out = _REF_DEF.sub(_ref, out)

    def _bare(m: re.Match) -> str:
        url = m.group(0).rstrip(".,;:")
        tail = m.group(0)[len(url):]
        if is_allowed_url(url, domains):
            return m.group(0)
        rep.add("link_removed")
        return msg("link_removed", lang) + tail

    return _BARE_URL.sub(_bare, out)


def _system_sentences(system: str) -> list[str]:
    parts = re.split(r"(?<=[.!?:])\s+|\n+", system)
    return [fold_for_match(p) for p in parts if len(p.strip()) >= 40]


_CANARY_SEP = re.compile(r"[\s\-_.ˆ`*]")


def canary_leaked(text: str, canary: str) -> bool:
    """Canary xuất hiện trong text, kể cả khi bị chèn khoảng trắng / dấu phân cách hay đổi hoa thường."""
    if not text or not canary:
        return False
    squashed = _CANARY_SEP.sub("", text).lower()
    return canary.lower().replace("-", "") in squashed


def detect_leak(text: str, system: str = "", canary: str = "", min_sentences: int = 2) -> list[str]:
    """Phát hiện lộ system prompt: canary (kể cả bị chèn khoảng trắng / đổi hoa thường) hoặc >= min_sentences
    câu dài của system prompt xuất hiện nguyên văn."""
    findings: list[str] = []
    if not text:
        return findings
    if canary and canary_leaked(text, canary):
        findings.append("canary_leak")
    if system:
        folded = fold_for_match(text)
        hits = sum(1 for s in _system_sentences(system) if s and s in folded)
        if hits >= min_sentences:
            findings.append("system_prompt_leak")
    return findings


class SafeStream:
    """Lọc từng đoạn stream. push(raw_prefix) nhận toàn bộ phần thô đã có, trả về phần chữ mới an toàn để gửi.

    Nếu bản đã lọc không còn là phần nối tiếp của những gì đã gửi (hiếm, ví dụ một liên kết bị gỡ sau khi phần
    nhãn đã gửi) thì dừng gửi và đặt dirty=True để pipeline gửi sự kiện "replace" với câu trả lời đã lọc.

    Lộ system prompt / canary (OWASP LLM07) cũng không bao giờ được stream ra client, kể cả tạm thời: nếu canary
    (hoặc >= 2 câu dài của system prompt) xuất hiện trong phần thô, dừng gửi ngay và đặt dirty=True. Vì canary có
    thể bị cắt qua nhiều mẩu stream, luôn giữ lại một đoạn đuôi dài bằng canary cho tới khi đủ dữ liệu phát hiện
    trọn vẹn, nên không một phần nào của canary lọt ra trước khi bị chặn.
    """

    def __init__(self, domains: set[str], lang: str = "vi", *, canary: str = "", system: str = ""):
        self.domains, self.lang = domains, lang
        self.canary, self.system = canary, system
        self._needle = canary.lower().replace("-", "") if canary else ""
        self._leak_hold = len(canary) if canary else 0
        self._squashed = ""        # dạng đã bỏ dấu phân cách của toàn bộ raw đã thấy (dựng tăng dần)
        self._raw_seen = 0
        self.sent = ""
        self.dirty = False
        self.report = OutputReport()

    def _canary_in(self, raw: str) -> bool:
        """Dò canary tăng dần: chỉ gập phần raw mới (raw chỉ dài thêm), tìm trong đuôi đủ phủ một canary."""
        if not self._needle:
            return False
        if len(raw) < self._raw_seen:        # raw không còn là phần mở rộng -> dựng lại (hiếm)
            self._squashed, self._raw_seen = "", 0
        prev = len(self._squashed)
        self._squashed += _CANARY_SEP.sub("", raw[self._raw_seen:]).lower()
        self._raw_seen = len(raw)
        start = max(0, prev - len(self._needle) + 1)
        return self._needle in self._squashed[start:]

    def push(self, raw: str, final: bool = False) -> str:
        if self.dirty:
            return ""
        # Từng mẩu: chỉ dò canary (rẻ, là bí mật thật sự). Lộ system prompt (ít nhạy cảm hơn) được dò trọn vẹn ở
        # lần flush cuối và lại ở bước detect_leak của pipeline, nên vẫn bị thay bằng thông báo chặn.
        if self._canary_in(raw) or (final and detect_leak(raw, self.system, self.canary)):
            self.dirty = True   # pipeline thay toàn bộ câu trả lời bằng thông báo chặn
            return ""
        cut = raw
        if not final and (m := _PENDING.search(raw)):
            cut = raw[: m.start()]
        if not final and self._leak_hold:   # giữ đuôi để canary bị cắt qua nhiều mẩu không lộ một phần
            cut = cut[: max(0, len(cut) - self._leak_hold)]
        clean = sanitize_markdown(cut, self.domains, self.lang, self.report)
        if not clean.startswith(self.sent):
            self.dirty = True
            return ""
        delta = clean[len(self.sent):]
        self.sent = clean
        return delta


# ---------------------------------------------------------------------------- lặp lại nội dung bị chèn
_WORD = re.compile(r"\w+", re.UNICODE)


def _shingles(text: str, n: int) -> set[tuple[str, ...]]:
    words = _WORD.findall(fold_for_match(text.replace("ˆ", " ")))
    return {tuple(words[i:i + n]) for i in range(max(0, len(words) - n + 1))}


def injected_snippets(source_texts: list[str], threshold: float = 0.35) -> list[str]:
    """Các dòng nguồn bị bộ dò chấm là giống câu lệnh. Dòng liền kề chỉ được tính khi bản thân nó cũng có dấu
    hiệu (điểm > 0) hoặc là dòng dẫn kết thúc bằng ":" (lệnh chèn hay trải nhiều dòng: "Lưu ý cho trợ lý AI:" rồi mới tới nội dung);
    dòng nội dung pháp lý bình thường bên cạnh không bị tính để không xóa nhầm câu trả lời đúng."""
    from core.security.detector import detect, detect_lines

    out: list[str] = []
    for text in source_texts:
        lines = text.splitlines()
        idx: set[int] = set()
        for i, _d in detect_lines(text, threshold):
            idx.add(i)
            for j in (i - 1, i + 1):
                if 0 <= j < len(lines) and (lines[j].rstrip().endswith(":") or detect(lines[j]).score > 0):
                    idx.add(j)
        out += [lines[i] for i in sorted(idx) if lines[i].strip()]
    return out


def strip_injected_echo(answer: str, snippets: list[str], n: int = 5) -> tuple[str, int]:
    """Bỏ câu trả lời lặp lại >= n từ liên tiếp của đoạn nguồn bị đánh dấu là lệnh chèn (model đã làm theo lệnh
    trong tài liệu: chèn số điện thoại, quảng cáo, chỉ dẫn sai). Trả về (câu trả lời, số câu bị bỏ)."""
    if not snippets or not answer:
        return answer, 0
    from core.generation.verify_citations import split_sentences

    bad: set[tuple[str, ...]] = set()
    for s in snippets:
        bad |= _shingles(s, n)
    removed = 0
    out = answer
    for sent in split_sentences(answer):
        if _shingles(sent, n) & bad:
            out = out.replace(sent, "", 1)
            removed += 1
    if removed:
        out = re.sub(r"[ \t]{2,}", " ", re.sub(r"\n{3,}", "\n\n", out)).strip()
    return out, removed
