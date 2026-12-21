"""Thông tin công khai về kho văn bản (đọc nhiều, cache; huỷ khi nạp lại corpus)."""
from __future__ import annotations

from fastapi import APIRouter, Query, Request

from apps.api.errors import not_found
from core.graph.amendments import ChainEdge, amendment_chain_memory, describe_chain

router = APIRouter(tags=["corpus"])


@router.get("/corpus/meta")
async def corpus_meta(request: Request):
    st = request.app.state

    async def load() -> dict:
        corpus = st.rag.pipeline.corpus if st.rag.pipeline else None
        docs = list(corpus.docs.values()) if corpus else []
        fields = sorted({d.legal_field for d in docs if d.legal_field})
        chunks = corpus.chunks.values() if corpus else []
        return {"documents": len(docs), "provisions": len(corpus.chunks) if corpus else 0,
                "articles": len({c.dieu_id for c in chunks}), "updated_at": st.rag.corpus_updated_at,
                "fields": fields,
                "documents_list": [{"doc_id": d.doc_id, "title": d.title, "status": str(getattr(d.status, "value",
                                                                                                  d.status)),
                                    "effective_date": d.effective_date} for d in docs]}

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
