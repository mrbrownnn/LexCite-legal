"""Xác nhận cạnh graph không chắc chắn bằng LLM nhỏ, theo lô (Message Batches API), LÚC NẠP DỮ LIỆU.

Không bao giờ gọi lúc người dùng hỏi. Đầu vào:
  - corpus.uncertain_edges (regex không xác định được đích, ví dụ dst = "?khoản 1 Điều 2 ...")
  - cạnh HUONG_DAN trong corpus.edges có confidence < 0.8
Mỗi cạnh thành một request trong một batch (rẻ hơn 50% so với gọi lẻ). Model trả về JSON đúng schema
(structured outputs) gồm: confirmed, target, reason.

Kết quả:
  - cạnh được xác nhận -> vào corpus.edges với method="llm"; nếu target là một id có thật trong corpus
    (văn bản, Điều, Khoản, Điểm) thì dùng target đó (giải quyết đích "?...").
  - cạnh bị bác -> bỏ khỏi uncertain_edges / edges.
  - cạnh sửa đổi/bãi bỏ/thay thế mới được xác nhận được áp dụng hiệu lực ngay.

    python -m core.ingest.cli --confirm-edges      # cần ANTHROPIC_API_KEY; model: LLM_SMALL_MODEL
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass, field, replace
from typing import Any

from core.corpus import Corpus
from core.models import Edge, EdgeType

log = logging.getLogger("graph.llm_confirm")

DEFAULT_MODEL = "claude-haiku-5-5"
CONFIDENCE_THRESHOLD = 0.8
VALIDITY_TYPES = {EdgeType.SUA_DOI_BO_SUNG, EdgeType.BAI_BO, EdgeType.THAY_THE}
RE_SO_HIEU = re.compile(r"\d{1,4}/\d{4}/[A-ZĐ0-9]+(?:-[A-ZĐ0-9]+)*")

ANSWER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "confirmed": {"type": "boolean", "description": "true nếu quan hệ giữa hai nút là đúng"},
        "target": {"type": "string",
                   "description": "id nút đích chính xác lấy từ danh sách ứng viên, hoặc chuỗi rỗng nếu không rõ"},
        "reason": {"type": "string", "description": "giải thích ngắn bằng tiếng Việt"},
    },
    "required": ["confirmed", "target", "reason"],
    "additionalProperties": False,
}

SYSTEM = (
    "Bạn là trợ lý kiểm tra quan hệ giữa các văn bản quy phạm pháp luật Việt Nam. "
    "Bạn nhận một câu căn cứ (evidence), nút nguồn, loại quan hệ và nút đích dự kiến. "
    "Chỉ xác nhận (confirmed=true) khi câu căn cứ thể hiện rõ quan hệ đó. "
    "Nếu nút đích chưa rõ hoặc có thể chính xác hơn, chọn đúng một id trong danh sách ứng viên làm target; "
    "không bịa id ngoài danh sách. Nếu không chắc, trả confirmed=false."
)

TYPE_LABEL = {
    EdgeType.SUA_DOI_BO_SUNG: "sửa đổi, bổ sung",
    EdgeType.THAY_THE: "thay thế",
    EdgeType.BAI_BO: "bãi bỏ",
    EdgeType.HUONG_DAN: "quy định chi tiết / hướng dẫn thi hành",
    EdgeType.DAN_CHIEU: "dẫn chiếu",
    EdgeType.DINH_NGHIA: "định nghĩa",
}


@dataclass
class ConfirmReport:
    batch_id: str = ""
    submitted: int = 0
    confirmed: list[Edge] = field(default_factory=list)
    rejected: list[Edge] = field(default_factory=list)
    resolved: int = 0               # số đích "?..." được giải quyết thành id có thật
    errored: list[str] = field(default_factory=list)   # custom_id lỗi / hết hạn / không parse được


def _exists(corpus: Corpus, node_id: str) -> bool:
    if not node_id:
        return False
    if node_id in corpus.docs or node_id in corpus._by_provision or node_id in corpus.articles:
        return True
    return any(p.startswith(node_id + ":") for p in corpus._by_provision)


def _candidate_ids(corpus: Corpus, edge: Edge, limit: int = 200) -> list[str]:
    """Ứng viên đích: các điều khoản của văn bản được nêu số hiệu trong câu căn cứ (hoặc của văn bản đích hiện tại)."""
    src_doc = edge.src.split(":")[0]
    docs = [d for d in RE_SO_HIEU.findall(f"{edge.evidence} {edge.dst}") if d in corpus.docs and d != src_doc]
    if not edge.dst.startswith("?") and edge.dst.split(":")[0] in corpus.docs:
        docs.insert(0, edge.dst.split(":")[0])
    if not docs:  # không nêu số hiệu: mọi văn bản khác văn bản nguồn
        docs = [d for d in corpus.docs if d != src_doc]
    docs = list(dict.fromkeys(docs))
    out: list[str] = list(docs)
    for d in docs:
        out += sorted({p for p in corpus._by_provision if p.split(":")[0] == d and "@" not in p})
    return out[:limit]


def _node_text(corpus: Corpus, node_id: str, max_chars: int = 1500) -> str:
    chunks = corpus.chunks_for_provision(node_id)
    if chunks:
        return "\n".join(c.text for c in chunks)[:max_chars]
    if node_id in corpus.docs:
        return corpus.docs[node_id].display_name
    return ""


def build_prompt(corpus: Corpus, edge: Edge) -> str:
    cands = _candidate_ids(corpus, edge)
    docs = "\n".join(f"- {d.doc_id}: {d.display_name}" for d in corpus.docs.values())
    return (
        f"Loại quan hệ: {edge.type} ({TYPE_LABEL.get(edge.type, '')})\n"
        f"Nút nguồn: {edge.src}\nNội dung nút nguồn:\n{_node_text(corpus, edge.src) or '(không có)'}\n\n"
        f"Câu căn cứ: {edge.evidence}\n"
        f"Nút đích dự kiến: {edge.dst}\n\n"
        f"Các văn bản trong kho:\n{docs}\n\n"
        f"Ứng viên id nút đích (định dạng số_hiệu:D<điều>:K<khoản>:<điểm>):\n" + "\n".join(cands)
    )


def select_edges(corpus: Corpus, threshold: float = CONFIDENCE_THRESHOLD) -> list[tuple[Edge, bool]]:
    """(cạnh, nằm_trong_uncertain?) cần xác nhận."""
    out = [(e, True) for e in dict.fromkeys(corpus.uncertain_edges)]
    out += [(e, False) for e in dict.fromkeys(corpus.edges) if e.type == EdgeType.HUONG_DAN and e.confidence < threshold]
    return out


def build_requests(corpus: Corpus, edges: list[tuple[Edge, bool]], model: str) -> list[dict]:
    return [
        {
            "custom_id": f"edge-{i}",
            "params": {
                "model": model,
                "max_tokens": 1024,
                "system": SYSTEM,
                "messages": [{"role": "user", "content": build_prompt(corpus, e)}],
                "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": ANSWER_SCHEMA}},
            },
        }
        for i, (e, _) in enumerate(edges)
    ]


def _first_text(message: Any) -> str:
    for block in getattr(message, "content", None) or []:
        if getattr(block, "type", None) == "text":
            return block.text
    return ""


def run_batch(client: Any, requests: list[dict], *, poll_interval: float = 30.0,
              timeout_s: float = 24 * 3600, sleep=time.sleep) -> tuple[str, dict[str, Any]]:
    """Gửi batch, chờ tới khi processing_status == 'ended', trả về (batch_id, {custom_id: result})."""
    batch = client.messages.batches.create(requests=requests)
    log.info("đã gửi batch %s (%d request)", batch.id, len(requests))
    waited = 0.0
    while batch.processing_status != "ended":
        if waited >= timeout_s:
            raise TimeoutError(f"batch {batch.id} chưa xong sau {timeout_s}s")
        sleep(poll_interval)
        waited += poll_interval
        batch = client.messages.batches.retrieve(batch.id)
    # Kết quả về theo thứ tự bất kỳ -> khóa theo custom_id.
    return batch.id, {r.custom_id: r.result for r in client.messages.batches.results(batch.id)}


def confirm_edges(corpus: Corpus, client: Any = None, *, model: str | None = None,
                  threshold: float = CONFIDENCE_THRESHOLD, poll_interval: float = 30.0,
                  sleep=time.sleep) -> ConfirmReport:
    """Xác nhận cạnh không chắc chắn và cập nhật corpus tại chỗ."""
    report = ConfirmReport()
    todo = select_edges(corpus, threshold)
    if not todo:
        return report
    if client is None:
        import anthropic

        client = anthropic.Anthropic()
    model = model or os.getenv("LLM_SMALL_MODEL", DEFAULT_MODEL)
    requests = build_requests(corpus, todo, model)
    report.submitted = len(requests)
    report.batch_id, results = run_batch(client, requests, poll_interval=poll_interval, sleep=sleep)

    drop_uncertain: set[Edge] = set()
    drop_edges: set[Edge] = set()
    new_edges: list[Edge] = []
    for req, (edge, uncertain) in zip(requests, todo, strict=True):
        res = results.get(req["custom_id"])
        if res is None or getattr(res, "type", None) != "succeeded":
            report.errored.append(req["custom_id"])
            continue
        try:
            ans = json.loads(_first_text(res.message))
            confirmed, target = bool(ans["confirmed"]), str(ans.get("target") or "").strip()
        except (ValueError, KeyError, TypeError):
            report.errored.append(req["custom_id"])
            continue
        if not confirmed:
            report.rejected.append(edge)
            (drop_uncertain if uncertain else drop_edges).add(edge)
            continue
        dst = edge.dst
        if target and target != dst and _exists(corpus, target):
            if dst.startswith("?"):
                report.resolved += 1
            dst = target
        if dst.startswith("?") or not dst:
            # Xác nhận có quan hệ nhưng không xác định được đích có thật: giữ trong uncertain để xem tay.
            report.errored.append(req["custom_id"])
            continue
        ok = replace(edge, dst=dst, method="llm", confidence=max(edge.confidence, 0.9))
        report.confirmed.append(ok)
        (drop_uncertain if uncertain else drop_edges).add(edge)
        new_edges.append(ok)

    corpus.uncertain_edges = [e for e in corpus.uncertain_edges if e not in drop_uncertain]
    corpus.edges = [e for e in corpus.edges if e not in drop_edges]
    existing = set(corpus.edges)
    added = [e for e in dict.fromkeys(new_edges) if e not in existing]
    corpus.add_edges(added)
    _apply_validity_for(corpus, [e for e in added if e.type in VALIDITY_TYPES])
    log.info("xác nhận cạnh: %d gửi, %d nhận, %d bác, %d giải quyết đích, %d lỗi", report.submitted,
             len(report.confirmed), len(report.rejected), report.resolved, len(report.errored))
    return report


def _apply_validity_for(corpus: Corpus, edges: list[Edge]) -> None:
    """Áp dụng hiệu lực chỉ cho các cạnh mới (apply_validity không idempotent với cạnh đã áp dụng)."""
    if not edges:
        return
    from core.graph.validity import apply_validity

    all_edges = corpus.edges
    corpus.edges = edges
    try:
        apply_validity(corpus)
    finally:
        corpus.edges = all_edges
