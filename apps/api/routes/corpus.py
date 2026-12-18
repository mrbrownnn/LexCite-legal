"""Thông tin công khai về kho văn bản (đọc nhiều, cache; huỷ khi nạp lại corpus)."""
from __future__ import annotations

from fastapi import APIRouter, Request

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
