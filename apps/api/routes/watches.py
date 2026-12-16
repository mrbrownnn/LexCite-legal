"""Theo dõi điều khoản: báo khi điều khoản bị sửa đổi / có phiên bản mới."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from apps.api.deps import AuthContext, get_auth, require_feature
from apps.api.errors import not_found

router = APIRouter(prefix="/watches", tags=["watches"])
watch_feature = require_feature("watch_provisions", "Theo dõi văn bản có trong gói Pro trở lên.")


class WatchIn(BaseModel):
    provision_id: str = Field(min_length=3, max_length=200)


def provision_info(corpus, provision_id: str) -> tuple[str, bool] | None:
    """-> (trích dẫn, đã thay đổi) hoặc None nếu không có trong kho văn bản công khai."""
    chunks = [corpus.chunks[c] for c in corpus._by_provision.get(provision_id, [])]
    if not chunks:
        chunks = corpus.chunks_for_provision(provision_id)
    if not chunks:
        return None
    changed = any(c.amended_by or (c.source_doc_id and c.source_doc_id != c.doc_id) or "@" in c.chunk_id
                  or c.valid_to is not None for c in chunks)
    base = next((c for c in chunks if c.provision_id == provision_id), chunks[0])
    return base.citation, changed


@router.get("")
async def list_watches(request: Request, auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    async with st.db.tenant_tx(auth.org_id) as conn:
        rows = await conn.fetch("SELECT provision_id, created_at, notified_at FROM provision_watches "
                                "WHERE user_id = $1 ORDER BY created_at DESC", auth.user_id)
    out = []
    for r in rows:
        info = provision_info(st.rag.pipeline.corpus, r["provision_id"])
        out.append({"provision_id": r["provision_id"], "citation": info[0] if info else r["provision_id"],
                    "created_at": r["created_at"], "changed": bool(info and info[1]) or r["notified_at"] is not None})
    return out


@router.post("", status_code=201)
async def add_watch(body: WatchIn, request: Request,
                    auth: AuthContext = Depends(watch_feature)):
    st = request.app.state
    info = provision_info(st.rag.pipeline.corpus, body.provision_id)
    if info is None:
        raise not_found("Không tìm thấy điều khoản.")
    async with st.db.tenant_tx(auth.org_id) as conn:
        await conn.execute("INSERT INTO provision_watches (user_id, org_id, provision_id) VALUES ($1, $2, $3) "
                           "ON CONFLICT DO NOTHING", auth.user_id, auth.org_id, body.provision_id)
    return {"provision_id": body.provision_id, "citation": info[0], "changed": info[1]}


@router.delete("/{provision_id:path}", status_code=204)
async def delete_watch(provision_id: str, request: Request, auth: AuthContext = Depends(get_auth)):
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        await conn.execute("DELETE FROM provision_watches WHERE user_id = $1 AND provision_id = $2", auth.user_id,
                           provision_id)
    return Response(status_code=204)
