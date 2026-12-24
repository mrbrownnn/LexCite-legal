"""Thông tin công khai về kho văn bản (đọc nhiều, cache; huỷ khi nạp lại corpus)."""
from __future__ import annotations

import re

from fastapi import APIRouter, Query, Request

from apps.api.errors import not_found
from core.graph.amendments import ChainEdge, amendment_chain_memory, describe_chain

router = APIRouter(tags=["corpus"])


_CLAUSE = re.compile(r"^(.+?:D[^:]+:K[^:]+)")


def corpus_meta_payload(corpus, updated_at: str | None) -> dict:
    """Số liệu công khai của kho, một nguồn duy nhất cho trang chủ.

    documents: văn bản; articles: điều có nội dung; clauses: khoản (provision_id dạng ...:D<n>:K<m>, kể cả khi
    chunk là điểm của khoản đó); provisions: số chunk đã lập chỉ mục (điều/khoản/điểm/bảng), giữ cho tương thích.
    """
    docs = list(corpus.docs.values()) if corpus else []
    chunks = list(corpus.chunks.values()) if corpus else []
    field_of = {d.doc_id: d.legal_field for d in docs}
    fields = sorted({f for f in field_of.values() if f})
    clauses = {m.group(1) for c in chunks if (m := _CLAUSE.match(c.provision_id))}
    detail: dict[str, dict] = {f: {"field": f, "documents": 0, "articles": set()} for f in fields}
    for d in docs:
        if d.legal_field:
            detail[d.legal_field]["documents"] += 1
    for c in chunks:
        f = field_of.get(c.doc_id) or c.legal_field
        if f in detail:
            detail[f]["articles"].add(c.dieu_id)
    return {
        "documents": len(docs),
        "articles": len({c.dieu_id for c in chunks}),
        "clauses": len(clauses),
        "provisions": len(chunks),
        "updated_at": updated_at,
        "fields": fields,
        "fields_detail": [{**v, "articles": len(v["articles"])} for v in detail.values()],
        "documents_list": [{"doc_id": d.doc_id, "title": d.title, "legal_field": d.legal_field,
                            "status": str(getattr(d.status, "value", d.status)), "effective_date": d.effective_date}
                           for d in docs],
    }


@router.get("/corpus/meta")
async def corpus_meta(request: Request):
    st = request.app.state

    async def load() -> dict:
        corpus = st.rag.pipeline.corpus if st.rag.pipeline else None
        return corpus_meta_payload(corpus, st.rag.corpus_updated_at)

    return await st.cache.get_or_load("corpus", "meta", load)


@router.get("/corpus/amendments")
async def amendment_history(request: Request, provision_id: str = Query(min_length=3, max_length=200)):
    """Lịch sử sửa đổi / thay thế / bãi bỏ của một điều khoản (bắc cầu), cho mục "Lịch sử sửa đổi" ở thẻ nguồn.

    Kho trong Postgres: recursive CTE `amendment_chain` trên legal_edges; kho từ file: cùng thuật toán trong bộ nhớ.
    """
    st = request.app.state
    corpus = st.rag.pipeline.corpus if st.rag.pipeline else None
    if corpus is None or not (corpus.chunks_for_provision(provision_id) or provision_id in corpus.docs):
        raise not_found("err.provisionNotFound")

    async def load() -> dict:
        if st.rag.settings.CORPUS_SOURCE == "postgres":
            from core.store.postgres import amendment_chain

            rows = await amendment_chain(await st.rag._pg_pool(), provision_id, with_depth=True)
            chain = [ChainEdge(e, d) for e, d in rows]
        else:
            chain = amendment_chain_memory(corpus.edges, provision_id)
        return {"provision_id": provision_id, "items": describe_chain(corpus, chain)}

    return await st.cache.get_or_load("corpus", f"amend:{provision_id}", load)
