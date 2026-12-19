"""Xuất corpus sang CSV để nạp vào Neo4j (chỉ dùng để khám phá graph bằng Cypher; hệ thống chạy không cần Neo4j).

    python -m scripts.export_neo4j --corpus data/corpus.real.json --out data/neo4j/import

Mô hình graph:
    (:Document)<-[:THUOC_VAN_BAN]-(:Article)<-[:THUOC_DIEU]-(:Provision)<-[:PHIEN_BAN_CUA]-(:Version)
    Cạnh pháp lý giữ nguyên tên loại trong corpus: SUA_DOI_BO_SUNG, THAY_THE, BAI_BO, HUONG_DAN, DAN_CHIEU, DINH_NGHIA
    giữa các nút có nhãn chung :Node {id}. Thuật ngữ được định nghĩa là (:Term). Id cạnh trỏ tới mà không có trong
    corpus (văn bản chưa nạp) thành (:Node:Unresolved).
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from core.corpus import Corpus


def _d(v) -> str:
    return v.isoformat() if v else ""


def _chunks(corpus: Corpus):
    return corpus.chunks.values() if isinstance(corpus.chunks, dict) else corpus.chunks


def export(corpus: Corpus, out: Path) -> dict[str, int]:
    out.mkdir(parents=True, exist_ok=True)

    def write(name: str, header: list[str], rows) -> int:
        n = 0
        with (out / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(header)
            for r in rows:
                w.writerow(r)
                n += 1
        return n

    counts = {}
    counts["documents"] = write("documents.csv",
                                ["id", "title", "doc_type", "issuer", "status", "issued_date", "effective_date",
                                 "expiry_date", "legal_field", "source_url"],
                                ([d.doc_id, d.title, d.doc_type, d.issuer, d.status, _d(d.issued_date),
                                  _d(d.effective_date), _d(d.expiry_date), d.legal_field, d.source_url]
                                 for d in corpus.docs.values()))

    def article_row(aid: str, text: str):
        doc_id = aid.rsplit(":", 1)[0]
        head = text.split("\n", 1)[0]
        return [aid, doc_id, aid.rsplit(":D", 1)[-1], head, text]

    counts["articles"] = write("articles.csv", ["id", "doc_id", "number", "heading", "text"],
                               (article_row(aid, text) for aid, text in corpus.articles.items()))

    provisions: dict[str, tuple[str, str, str]] = {}
    for c in _chunks(corpus):
        if c.provision_id not in provisions or c.chunk_id == c.provision_id:
            provisions[c.provision_id] = (c.dieu_id, c.doc_id, c.citation)
    counts["provisions"] = write("provisions.csv", ["id", "article_id", "doc_id", "citation"],
                                 ([pid, *v] for pid, v in provisions.items()))
    counts["versions"] = write("versions.csv",
                               ["id", "provision_id", "source_doc_id", "valid_from", "valid_to", "kind", "text",
                                "breadcrumb"],
                               ([c.chunk_id, c.provision_id, c.source_doc_id or c.doc_id, _d(c.valid_from),
                                 _d(c.valid_to), c.kind, c.text, c.breadcrumb] for c in _chunks(corpus)))

    def edge_rows(edges, uncertain: bool):
        for e in edges:
            yield [e.src, e.dst, str(e.type), e.evidence, e.confidence, e.method, uncertain]

    counts["edges"] = write("edges.csv", ["src", "dst", "type", "evidence", "confidence", "method", "uncertain"],
                            [*edge_rows(corpus.edges, False), *edge_rows(corpus.uncertain_edges, True)])
    return counts


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--corpus", type=Path, default=Path("data/corpus.real.json"))
    ap.add_argument("--out", type=Path, default=Path("data/neo4j/import"))
    a = ap.parse_args()
    counts = export(Corpus.load(a.corpus), a.out)
    print(" ".join(f"{k}={v}" for k, v in counts.items()), "->", a.out)


if __name__ == "__main__":
    main()
