"""Đường tắt khi hỏi đích danh: "Điều 105 Bộ luật Lao động", "khoản 1 Điều 35 BLLĐ", "Điều 3 TT 111/2013/TT-BTC".

Câu hỏi tiếng Anh: "Article 35 of the Labour Code", "Clause 1 Article 35", "Article 35(1)", "Article 35.1",
"Article 3 of Decree 145/2020" — tên văn bản tiếng Anh được đổi sang tên tiếng Việt (EN_DOC_NAMES, DOC_KINDS_EN).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from core.graph.extract_edges import SO_HIEU, provision_id

if TYPE_CHECKING:
    from core.corpus import Corpus

RE_DIRECT = re.compile(
    r"(?:điểm\s+(?P<diem>[a-zđ]\d{0,2})\s*,?\s*(?:của\s+)?)?(?:khoản\s+(?P<khoan>\d+[a-z]?)\s*,?\s*(?:của\s+)?)?"
    r"điều\s+(?P<dieu>\d+[a-z]?)\b"
    r"(?:\s+(?:của\s+|tại\s+|trong\s+)?(?P<doc>[^?,;]{2,80}))?",
    re.IGNORECASE,
)
RE_DIRECT_EN = re.compile(
    r"(?:point\s+(?P<diem>[a-z])\s*,?\s*(?:of\s+)?)?(?:clause\s+(?P<khoan>\d+[a-z]?)\s*,?\s*(?:of\s+)?)?"
    r"article\s+(?P<dieu>\d+[a-z]?)(?!\w)(?:\((?P<khoan2>\d+)\)(?:\((?P<diem2>[a-z])\))?|\.(?P<khoan3>\d+)(?!\d))?"
    r"(?:\s*,?\s+(?:of\s+|in\s+|under\s+)?(?:the\s+)?(?P<doc>[^?,;]{2,80}))?",
    re.IGNORECASE,
)
RE_SO = re.compile(SO_HIEU)

# Tên văn bản tiếng Anh thông dụng -> tên tiếng Việt (để corpus.resolve_doc tìm được).
EN_DOC_NAMES: dict[str, str] = {
    "labour code": "Bộ luật Lao động",
    "labor code": "Bộ luật Lao động",
    "civil code": "Bộ luật Dân sự",
    "law on social insurance": "Luật Bảo hiểm xã hội",
    "social insurance law": "Luật Bảo hiểm xã hội",
    "law on personal income tax": "Luật Thuế thu nhập cá nhân",
    "personal income tax law": "Luật Thuế thu nhập cá nhân",
    "pit law": "Luật Thuế thu nhập cá nhân",
    "law on employment": "Luật Việc làm",
    "employment law": "Luật Việc làm",
}
DOC_KINDS_EN: dict[str, str] = {
    "decree": "Nghị định", "circular": "Thông tư", "law": "Luật", "code": "Bộ luật",
    "resolution": "Nghị quyết", "decision": "Quyết định", "ordinance": "Pháp lệnh",
}
_RE_KIND_NUM = re.compile(r"^(" + "|".join(DOC_KINDS_EN) + r")\s+(?:no\.?\s*)?(\d{1,4}(?:/\d{4})?)\b", re.IGNORECASE)


def english_doc_name(name: str) -> str | None:
    """"Labour Code" -> "Bộ luật Lao động"; "Decree 145/2020" / "Decree No. 145" -> "Nghị định 145/2020"."""
    key = re.sub(r"\s+", " ", name.strip().lower())
    key = re.sub(r"^the ", "", key)
    if key in EN_DOC_NAMES:
        return EN_DOC_NAMES[key]
    if m := _RE_KIND_NUM.match(key):
        return f"{DOC_KINDS_EN[m.group(1).lower()]} {m.group(2)}"
    return None


def _resolve_tail(tail: str, corpus: Corpus, english: bool) -> str | None:
    if (so := RE_SO.search(tail)) and (doc_id := corpus.resolve_doc("", so.group(0))):
        return doc_id
    words = tail.split()
    for n in range(len(words), 0, -1):  # thử dần tiền tố dài nhất của phần đuôi làm tên văn bản
        name = " ".join(words[:n])
        if english:
            name = english_doc_name(name) or ""
        if name and (doc_id := corpus.resolve_doc(name, None)):
            return doc_id
    return None


@dataclass
class DirectRef:
    provision_id: str
    doc_id: str


def find_direct_refs(question: str, corpus: Corpus, doc_hint: str | None = None) -> list[DirectRef]:
    out: list[DirectRef] = []
    for english, rx in ((False, RE_DIRECT), (True, RE_DIRECT_EN)):
        for m in rx.finditer(question):
            tail = re.sub(r"\.\s.*$|\.$", "", m.group("doc") or "")  # cắt ở cuối câu (giữ "." trong số hiệu)
            doc_id = (_resolve_tail(tail, corpus, english) if tail else None) or doc_hint
            if not doc_id:
                continue
            khoan, diem = m.group("khoan"), m.group("diem")
            if english:
                khoan = khoan or m.group("khoan2") or m.group("khoan3")
                diem = diem or m.group("diem2")
            pid = provision_id(doc_id, m.group("dieu").lower(), (khoan or "").lower() or None,
                               (diem or "").lower() or None)
            if all(r.provision_id != pid for r in out):
                out.append(DirectRef(pid, doc_id))
    return out
