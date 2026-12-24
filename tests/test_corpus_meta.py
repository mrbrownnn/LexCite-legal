"""Public corpus stats (/corpus/meta): one source for the landing page, with explicit units."""
from __future__ import annotations

import re
from types import SimpleNamespace

from apps.api.routes.corpus import corpus_meta_payload


def test_meta_counts_documents_articles_clauses(corpus):
    m = corpus_meta_payload(corpus, "2026-12-19T05:36:11+00:00")
    chunks = list(corpus.chunks.values())
    clause_ids = {re.match(r"^(.+?:D[^:]+:K[^:]+)", c.provision_id).group(1)
                  for c in chunks if re.match(r"^(.+?:D[^:]+:K[^:]+)", c.provision_id)}
    assert m["documents"] == len(corpus.docs)
    assert m["articles"] == len({c.dieu_id for c in chunks})
    assert m["clauses"] == len(clause_ids) > 0
    # provisions stays the chunk count (backward compatible) and is not the clause count
    assert m["provisions"] == len(chunks)
    assert m["articles"] <= m["clauses"] <= m["provisions"]
    assert m["updated_at"] == "2026-12-19T05:36:11+00:00"


def test_meta_points_count_towards_their_clause():
    doc = SimpleNamespace(doc_id="X", title="X", legal_field="lao_dong", status="Còn hiệu lực",
                          effective_date="2021-01-01")
    ids = ["X:D1", "X:D2:intro", "X:D2:K1", "X:D2:K2:a", "X:D2:K2:b", "X:D2:K2:đ", "X:D3:K1:a"]
    chunks = {i: SimpleNamespace(provision_id=i, doc_id="X", dieu_id=i.split(":")[0] + ":" + i.split(":")[1],
                                 legal_field="lao_dong") for i in ids}
    m = corpus_meta_payload(SimpleNamespace(docs={"X": doc}, chunks=chunks), None)
    # D2:K1, D2:K2 (three points = one clause), D3:K1
    assert (m["articles"], m["clauses"], m["provisions"]) == (3, 3, 7)


def test_meta_per_field_detail(corpus):
    m = corpus_meta_payload(corpus, None)
    detail = {d["field"]: d for d in m["fields_detail"]}
    assert set(detail) == set(m["fields"]) == {"lao_dong", "mau"}
    assert sum(d["documents"] for d in detail.values()) == m["documents"]
    assert detail["mau"]["documents"] == 3 and detail["lao_dong"]["articles"] > 0
    assert all(item["legal_field"] for item in m["documents_list"])


def test_meta_empty_corpus():
    m = corpus_meta_payload(None, None)
    assert (m["documents"], m["articles"], m["clauses"], m["provisions"]) == (0, 0, 0, 0)
