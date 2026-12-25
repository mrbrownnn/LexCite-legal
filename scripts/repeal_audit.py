"""Đối chiếu câu bãi bỏ / thay thế / hết hiệu lực trong nguyên văn với cạnh của graph.

    python scripts/repeal_audit.py --manifest data/manifest.real.jsonl

Mỗi dòng ngoài ngoặc kép có "bãi bỏ", "hết hiệu lực", "ngưng hiệu lực", "thay thế" và nêu số hiệu một văn bản có trong
corpus phải có ít nhất một cạnh BAI_BO / THAY_THE / SUA_DOI_BO_SUNG từ chính nút đó (hoặc từ văn bản chứa nó) tới văn bản
được nêu. In các dòng không có: là danh sách để người đọc nguyên văn, không phải mọi dòng đều là lỗi ("... được sửa đổi
theo Luật số X" chỉ mô tả). Cũng in các cạnh bãi bỏ có văn bản đích trong corpus nhưng không khớp nút hay chunk nào, và
các cạnh đang chờ duyệt. Mã thoát 0: đây là công cụ rà soát, không phải cổng kiểm tra.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from core.corpus import Corpus
from core.graph.extract_edges import RE_INSTRUCTION, RE_MARKER, _drop_amended_lists, strip_quotes
from core.ingest.cli import build_corpus
from core.models import EdgeType, NodeLevel

RE_REPEAL = re.compile(r"[Bb]ãi bỏ|hết hiệu lực|ngưng hiệu lực|[Tt]hay thế")
RE_SO = re.compile(r"\d{1,4}/\d{4}/[A-ZĐ0-9]+(?:-[A-ZĐ0-9]+)*")
TYPES = {EdgeType.BAI_BO, EdgeType.THAY_THE, EdgeType.SUA_DOI_BO_SUNG}


def unmatched_lines(corpus: Corpus) -> list[tuple[str, str, str]]:
    """(id nút, số hiệu đích chưa có cạnh, dòng nguyên văn)."""
    targets: dict[str, set[str]] = {}
    whole: dict[str, list[tuple[str, str]]] = {}
    for e in corpus.edges:
        if e.type in TYPES:
            targets.setdefault(e.src, set()).add(e.dst.split(":")[0])
            if ":" not in e.src:  # cạnh cấp văn bản chỉ được tính cho đúng câu làm căn cứ của nó
                whole.setdefault(e.src, []).append((e.dst.split(":")[0], " ".join(e.evidence.split())[:60]))
    out = []
    for doc_id, parsed in corpus._parsed.items():
        for node in parsed.iter_nodes():
            if node.level not in (NodeLevel.DIEU, NodeLevel.KHOAN, NodeLevel.DIEM):
                continue
            below = {t for src, ts in targets.items() if src == node.node_id or src.startswith(node.node_id + ":")
                     for t in ts}
            parent = next((t for t in [(node.parent_id or "")] if ":D" in t), "")
            lead = corpus._parsed[doc_id].by_id().get(parent) if parent else None
            listed = bool(lead and RE_REPEAL.search(strip_quotes(lead.text or "").split("\n", 1)[0]))
            for line in strip_quotes("\n".join(x for x in (node.title, node.text, node.tail) if x)).split("\n"):
                if not (listed or RE_REPEAL.search(line)):
                    continue
                flat = " ".join(line.split())
                from_doc = {t for t, ev in whole.get(doc_id, ()) if ev in flat}
                for so in dict.fromkeys(RE_SO.findall(_drop_amended_lists(line))):
                    if so in corpus.docs and so != doc_id and so not in below | from_doc:
                        out.append((node.node_id, so, line.strip()))
    return out


def silent_appendix_lines(corpus: Corpus) -> list[tuple[str, str]]:
    """Câu dẫn "Bãi bỏ / Thay thế / Sửa đổi ... Phụ lục ..." mà nút không có cạnh tới phụ lục nào, kể cả chờ duyệt."""
    have = {e.src for e in corpus.edges if ":PL" in e.dst and e.type in TYPES}
    have |= {e.src for e in corpus.uncertain_edges if e.type in TYPES}
    out = []
    for parsed in corpus._parsed.values():
        for node in parsed.iter_nodes():
            if node.level not in (NodeLevel.DIEU, NodeLevel.KHOAN, NodeLevel.DIEM):
                continue
            covered = any(src == node.node_id or src.startswith(node.node_id + ":") for src in have)
            for line in "" if covered else strip_quotes(node.text or "").split("\n"):
                if RE_INSTRUCTION.match(RE_MARKER.sub("", line)) and re.search(r"Phụ lục|[Mm]ẫu số|[Ss]ố thứ tự", line):
                    out.append((node.node_id, line.strip()))
    return out


def dangling_repeals(corpus: Corpus) -> list:
    nodes = {n.node_id for p in corpus._parsed.values() for n in p.iter_nodes()}
    return [e for e in dict.fromkeys(corpus.edges) if e.type == EdgeType.BAI_BO and e.dst.split(":")[0] in corpus.docs
            and e.dst not in corpus.docs and e.dst not in nodes and not corpus.chunks_for_provision(e.dst)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", type=Path, default=Path("data/manifest.real.jsonl"))
    ap.add_argument("--width", type=int, default=400)
    args = ap.parse_args()
    corpus = build_corpus(args.manifest)
    rows = unmatched_lines(corpus)
    print(f"# {len(rows)} câu bãi bỏ / thay thế / hết hiệu lực chưa có cạnh tới văn bản được nêu")
    for nid, so, line in rows:
        print(f"{nid} -> {so}: {line[:args.width]}")
    silent = silent_appendix_lines(corpus)
    print(f"# {len(silent)} câu bãi bỏ / thay thế / sửa đổi phụ lục, mẫu biểu chưa có cạnh")
    for nid, line in silent:
        print(f"{nid}: {line[:args.width]}")
    dang = dangling_repeals(corpus)
    print(f"# {len(dang)} cạnh bãi bỏ trỏ tới điều khoản không có trong corpus")
    for e in dang:
        print(f"{e.src} -> {e.dst}: {e.evidence[:args.width]}")
    unc = [e for e in corpus.uncertain_edges if e.type in TYPES]
    print(f"# {len(unc)} cạnh sửa đổi / bãi bỏ chờ duyệt")
    for e in unc:
        print(f"{e.src} -> {e.dst} [{e.type}]: {e.evidence[:args.width]}")


if __name__ == "__main__":
    main()
