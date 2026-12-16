"""Đường tắt khi hỏi đích danh: "Điều 105 Bộ luật Lao động", "khoản 1 Điều 35 BLLĐ", "Điều 3 TT 111/2013/TT-BTC"."""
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
RE_SO = re.compile(SO_HIEU)


@dataclass
class DirectRef:
    provision_id: str
    doc_id: str


def find_direct_refs(question: str, corpus: Corpus, doc_hint: str | None = None) -> list[DirectRef]:
    out: list[DirectRef] = []
    for m in RE_DIRECT.finditer(question):
        doc_id = None
        tail = re.sub(r"\.\s.*$|\.$", "", m.group("doc") or "")  # cắt ở cuối câu (giữ "." trong số hiệu)
        if so := RE_SO.search(tail):
            doc_id = corpus.resolve_doc("", so.group(0))
        if doc_id is None and tail:
            # thử dần tiền tố dài nhất của phần đuôi làm tên văn bản
            words = tail.split()
            for n in range(len(words), 0, -1):
                if doc_id := corpus.resolve_doc(" ".join(words[:n]), None):
                    break
        doc_id = doc_id or doc_hint
        if not doc_id:
            continue
        pid = provision_id(doc_id, m.group("dieu").lower(), (m.group("khoan") or "").lower() or None,
                           (m.group("diem") or "").lower() or None)
        out.append(DirectRef(pid, doc_id))
    return out
