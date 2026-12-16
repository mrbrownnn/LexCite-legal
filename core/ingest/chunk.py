"""Chunking theo cấu trúc, kiểu small-to-big.

- Đơn vị tìm kiếm: Khoản (Khoản dài có Điểm thì tách theo Điểm, kèm câu dẫn của Khoản).
- Điều không có Khoản: cả Điều là một chunk.
- Mỗi chunk mang đường dẫn ngữ cảnh (breadcrumb) để embed, và dieu_id để
  lúc sinh câu trả lời đưa cả Điều vào model.
- Phụ lục / bảng: mỗi bảng một chunk kèm tiêu đề phụ lục.
- Tài liệu không có cấu trúc: cắt theo đoạn rồi gộp đoạn liền kề (semantic_chunk).
"""
from __future__ import annotations

import re
from collections.abc import Callable, Sequence

import numpy as np

from core.ingest.parse_structure import ParseResult
from core.models import Chunk, Document, Node, NodeLevel

MAX_KHOAN_CHARS = 1200   # khoản dài hơn mức này và có điểm thì tách theo điểm
SEP = " › "


def _short_doc_name(doc: Document) -> str:
    year = doc.issued_date.year if doc.issued_date else ""
    return f"{doc.title} {year}".strip()


def citation_label(node_chain: Sequence[Node], doc: Document) -> str:
    """'Điểm a Khoản 1 Điều 35 Bộ luật Lao động số 45/2019/QH14'."""
    parts = [n.label() for n in node_chain if n.level in (NodeLevel.DIEM, NodeLevel.KHOAN, NodeLevel.DIEU)]
    return f"{' '.join(parts)} {doc.display_name}".strip()


def build_chunks(parsed: ParseResult, doc: Document) -> tuple[list[Chunk], dict[str, str]]:
    """Trả về (chunks, articles) với articles = {dieu_id: toàn văn Điều}."""
    chunks: list[Chunk] = []
    articles: dict[str, str] = {}
    doc_name = _short_doc_name(doc)

    def mk(node_id: str, dieu: Node, text: str, trail: list[str], chain: list[Node], kind: str = "provision"):
        chunks.append(Chunk(
            chunk_id=node_id, provision_id=node_id, doc_id=doc.doc_id, dieu_id=dieu.node_id,
            text=text.strip(), breadcrumb=SEP.join([doc_name, *trail]),
            citation=citation_label(chain, doc), valid_from=doc.effective_date, valid_to=doc.expiry_date,
            source_doc_id=doc.doc_id, kind=kind, legal_field=doc.legal_field, rank=doc.rank, ocr=doc.ocr,
        ))

    def visit(node: Node, trail: list[str]) -> None:
        here = f"{node.label()} {node.title}".strip() if node.title else node.label()
        if node.level in (NodeLevel.PHAN, NodeLevel.CHUONG, NodeLevel.MUC):
            for c in node.children:
                visit(c, [*trail, here])
            return
        if node.level == NodeLevel.PHU_LUC:
            articles[node.node_id] = node.full_text()
            for i, block in enumerate(_split_tables(node.text)):
                mk(f"{node.node_id}:T{i}", node, block, [*trail, here], [node], kind="table")
            return
        if node.level != NodeLevel.DIEU:
            return

        dieu = node
        articles[dieu.node_id] = dieu.full_text()
        dieu_trail = [*trail, here]
        khoans = [c for c in dieu.children if c.level == NodeLevel.KHOAN]
        if not khoans:
            mk(dieu.node_id, dieu, dieu.full_text(), dieu_trail, [dieu])
            return
        if dieu.text:  # câu dẫn của Điều trước Khoản 1
            mk(f"{dieu.node_id}:intro", dieu, dieu.text, dieu_trail, [dieu])
        for k in khoans:
            k_trail = [*dieu_trail, k.label()]
            diems = [c for c in k.children if c.level == NodeLevel.DIEM]
            full = k.full_text()
            if diems and len(full) > MAX_KHOAN_CHARS:
                for d in diems:
                    # Kèm câu dẫn của khoản để điểm đứng riêng vẫn đủ nghĩa.
                    body = f"{k.number}. {k.text}\n{d.full_text()}" if k.text else d.full_text()
                    mk(d.node_id, dieu, body, [*k_trail, d.label()], [d, k, dieu])
                if k.tail:  # đoạn kết sau danh sách điểm: chunk riêng, kèm câu dẫn
                    body = f"{k.number}. {k.text}\n{k.tail}" if k.text else k.tail
                    mk(f"{k.node_id}:tail", dieu, body, k_trail, [k, dieu])
            else:
                mk(k.node_id, dieu, full, k_trail, [k, dieu])

    for root in parsed.roots:
        visit(root, [])
    return chunks, articles


MAX_TABLE_CHARS = 1500   # bảng dài hơn: cắt theo nhóm dòng, mỗi phần lặp lại dòng tiêu đề


def _split_tables(text: str) -> list[str]:
    """Tách khối bảng markdown và đoạn văn trong phụ lục; bảng dài cắt theo dòng (giữ tiêu đề cột)."""
    blocks, cur, in_table = [], [], False
    for line in text.splitlines():
        is_row = line.startswith("|")
        if cur and is_row != in_table:
            blocks.append("\n".join(cur))
            cur = []
        in_table = is_row
        cur.append(line)
    if cur:
        blocks.append("\n".join(cur))
    out: list[str] = []
    for b in blocks:
        if not b.strip():
            continue
        if b.startswith("|") and len(b) > MAX_TABLE_CHARS:
            out += _split_long_table(b.splitlines())
        else:
            out.append(b)
    return out or [text]


def _split_long_table(rows: list[str]) -> list[str]:
    head_n = 2 if len(rows) > 1 and set(rows[1].replace(" ", "")) <= set("|-:") else 1
    head, body = rows[:head_n], rows[head_n:]
    parts, cur = [], []
    for r in body:
        if cur and sum(map(len, head + cur)) + len(r) > MAX_TABLE_CHARS:
            parts.append("\n".join(head + cur))
            cur = []
        cur.append(r)
    if cur:
        parts.append("\n".join(head + cur))
    return parts


def semantic_chunk(
    text: str,
    embed: Callable[[list[str]], np.ndarray],
    *,
    threshold: float = 0.75,
    max_chars: int = 1500,
) -> list[str]:
    """Cho tài liệu không có cấu trúc (công văn, bài hướng dẫn): cắt theo đoạn,
    gộp đoạn liền kề có embedding gần nhau (cosine >= threshold)."""
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    if not paras:
        return []
    vecs = embed(paras)
    vecs = vecs / (np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9)
    out, cur, cur_vec = [], [paras[0]], vecs[0]
    for p, v in zip(paras[1:], vecs[1:]):
        if float(cur_vec @ v) >= threshold and sum(map(len, cur)) + len(p) <= max_chars:
            cur.append(p)
            cur_vec = (cur_vec + v) / np.linalg.norm(cur_vec + v)
        else:
            out.append("\n".join(cur))
            cur, cur_vec = [p], v
    out.append("\n".join(cur))
    return out
