"""Nạp dữ liệu: đọc manifest -> parse -> chunk -> graph -> lưu corpus.json (và tùy chọn nạp Postgres).

    python -m core.ingest.cli --manifest data/manifest.jsonl --out data/corpus.json [--postgres] [--confirm-edges]

Mỗi dòng manifest (JSONL):
    {"path": "data/raw/45_2019_QH14.html", "title": "Bộ luật Lao động", "legal_field": "lao_dong",
     "aliases": ["BLLĐ 2019"], "source_url": "https://vbpl.vn/...", "doc_id": "45/2019/QH14",
     "effective_date": "2021-01-01", "ocr": false}
Trường nào để trống thì được đoán từ nội dung văn bản (core/ingest/metadata.py).

Trường không thuộc Document (fetch_url, notes, verified_from, unverified, amended_by, amends, replaced_by,
replaces, guides, partially_repealed_by...) được giữ trong Document.extra.

`text_fixes`: [{"line": "<dòng lỗi>", "replace": "<dòng đúng>", "source": "<bản chính thức đối chiếu>"}] sửa dòng
tiêu đề bị lỗi trong bản HTML nguồn (ví dụ vbpl.vn mất chữ "Điều 12." hoặc tách "Điều 2 2 ."), theo một bản chính
thức khác (Công báo). Dòng lỗi phải khớp nguyên dòng và đúng một lần; nếu không, bản sửa bị bỏ qua và ghi cảnh báo
(nguồn đã đổi: cần rà lại). Quan hệ replaced_by/replaces/guides
thành cạnh doc-level method="manifest" (core/graph/manifest_edges.py). Các trường metadata có trong manifest
(status, expiry_date, effective_date, issued_date) là metadata chính thức: ghi vào extra["official_fields"]
và không bị apply_validity ghi đè.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
from dataclasses import fields
from datetime import date
from pathlib import Path

from core.corpus import Corpus
from core.ingest.html_to_text import html_to_text
from core.ingest.metadata import extract_metadata
from core.models import DocType, Document, ValidityStatus

log = logging.getLogger("ingest")

DATE_FIELDS = ("issued_date", "effective_date", "expiry_date")
DOC_FIELDS = {f.name for f in fields(Document)} - {"extra"}
OFFICIAL_FIELDS = ("status", "expiry_date", "effective_date", "issued_date")


def split_entry(entry: dict) -> tuple[dict, dict]:
    """Tách dòng manifest thành (tham số Document, phần phụ cho Document.extra). Không sửa entry."""
    doc_kw = {k: v for k, v in entry.items() if k in DOC_FIELDS}
    extra = {k: v for k, v in entry.items() if k not in DOC_FIELDS and k != "path"}
    for k in DATE_FIELDS:
        if isinstance(doc_kw.get(k), str) and doc_kw[k]:
            doc_kw[k] = date.fromisoformat(doc_kw[k])
    if isinstance(doc_kw.get("status"), str):
        doc_kw["status"] = ValidityStatus(doc_kw["status"])
    if isinstance(doc_kw.get("doc_type"), str):
        doc_kw["doc_type"] = DocType(doc_kw["doc_type"])
    official = [k for k in OFFICIAL_FIELDS if doc_kw.get(k)]
    if official:
        extra["official_fields"] = official
    return doc_kw, extra


def read_source(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() in (".html", ".htm"):
        return html_to_text(raw)
    return raw


def apply_text_fixes(text: str, fixes: list[dict], doc_id: str = "") -> str:
    """Thay nguyên dòng theo `text_fixes` của manifest (chỉ khi dòng lỗi xuất hiện đúng một lần)."""
    lines = text.splitlines()
    for fx in fixes or ():
        hits = [i for i, ln in enumerate(lines) if ln.strip() == fx["line"].strip()]
        if len(hits) != 1:
            log.warning("%s: text_fix không áp dụng (%d dòng khớp): %r", doc_id, len(hits), fx["line"])
            continue
        lines[hits[0]] = fx["replace"]
    return "\n".join(lines)


def build_corpus(manifest: Path) -> Corpus:
    corpus = Corpus()
    base = manifest.parent
    for line_no, line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        entry = json.loads(line)
        path = Path(entry.pop("path"))
        if not path.is_absolute():
            path = (base / path) if (base / path).exists() else path
        if not path.exists():  # chưa tải được (không có fetch_url / lỗi crawl): bỏ qua, không dừng cả job
            log.warning("manifest dòng %d (%s): không có file %s, bỏ qua", line_no, entry.get("doc_id"), path)
            continue
        if path.suffix.lower() == ".pdf":  # PDF scan -> OCR (core/ingest/ocr.py), đánh dấu doc.ocr
            from core.ingest.ocr import extract_pdf_text

            text, used_ocr = extract_pdf_text(path)
            entry["ocr"] = bool(entry.get("ocr")) or used_ocr
        else:
            text = read_source(path)
        if fixes := entry.get("text_fixes"):
            text = apply_text_fixes(text, fixes, entry.get("doc_id", ""))
        doc_kw, extra = split_entry(entry)
        doc = extract_metadata(text, **doc_kw)
        doc.extra = extra
        if not doc.doc_id:
            raise ValueError(f"manifest dòng {line_no}: không xác định được số hiệu, hãy điền doc_id")
        corpus.add_document(doc, text)
        log.info("nạp %s (%s): %d chunk", doc.doc_id, doc.title, sum(1 for c in corpus.chunks.values()
                                                                        if c.doc_id == doc.doc_id))
    corpus.build_graph()
    log.info("graph: %d cạnh, %d cạnh cần xác nhận", len(corpus.edges), len(corpus.uncertain_edges))
    return corpus


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default="data/manifest.jsonl", type=Path)
    ap.add_argument("--out", default="data/corpus.json", type=Path)
    ap.add_argument("--postgres", action="store_true", help="nạp vào Postgres (cần DATABASE_URL và TEI)")
    ap.add_argument("--confirm-edges", action="store_true",
                    help="xác nhận cạnh không chắc chắn bằng LLM nhỏ qua Message Batches (cần ANTHROPIC_API_KEY)")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    corpus = build_corpus(args.manifest)
    if args.confirm_edges:
        from core.graph.llm_confirm import confirm_edges

        confirm_edges(corpus)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    corpus.save(args.out)
    log.info("đã lưu %s: %d văn bản, %d chunk", args.out, len(corpus.docs), len(corpus.chunks))
    if args.postgres:
        from core.store.neo4j_graph import load_graph
        from core.store.postgres import load_corpus_to_postgres

        try:
            from apps.api.settings import get_settings

            settings = get_settings()
        except ImportError:  # chạy độc lập không có apps/: đọc DATABASE_URL, TEI_EMBED_URL từ môi trường
            settings = os.environ["DATABASE_URL"]
        log.info("postgres: %s", asyncio.run(load_corpus_to_postgres(corpus, settings)))
        log.info("neo4j: %s", asyncio.run(load_graph(corpus, settings)))


if __name__ == "__main__":
    main()
