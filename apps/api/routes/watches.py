"""Theo dõi điều khoản: báo khi điều khoản bị sửa đổi / có phiên bản mới."""
from __future__ import annotations

import hashlib
from datetime import date, datetime

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from apps.api.deps import AuthContext, get_auth, require_feature
from apps.api.errors import not_found

router = APIRouter(prefix="/watches", tags=["watches"])
watch_feature = require_feature("watch_provisions", "err.planWatches")


class WatchIn(BaseModel):
    provision_id: str = Field(min_length=3, max_length=200)


def _provision_chunks(corpus, provision_id: str) -> list:
    chunks = [corpus.chunks[c] for c in corpus._by_provision.get(provision_id, [])]
    return chunks or corpus.chunks_for_provision(provision_id)


def _change_dates(corpus, chunks) -> list[date]:
    """Ngày các thay đổi của điều khoản có hiệu lực: phiên bản mới bắt đầu, phiên bản cũ hết hiệu lực, văn bản
    sửa đổi có hiệu lực (hoặc ban hành)."""
    out: list[date] = []
    for c in chunks:
        if c.valid_from and ("@" in c.chunk_id or (c.source_doc_id and c.source_doc_id != c.doc_id)):
            out.append(c.valid_from)
        if c.valid_to:
            out.append(c.valid_to)
        for d in c.amended_by:
            doc = corpus.docs.get(d)
            if doc and (doc.effective_date or doc.issued_date):
                out.append(doc.effective_date or doc.issued_date)
    return out


def provision_fingerprint(chunks) -> str:
    """Dấu vân tay trạng thái phiên bản của điều khoản (phiên bản, khoảng hiệu lực, văn bản sửa đổi) — không gồm nội
    dung chữ, để sửa lỗi chính tả/OCR khi nạp lại không bị coi là sửa đổi."""
    parts = sorted(f"{c.chunk_id}|{c.valid_from}|{c.valid_to}|{','.join(sorted(c.amended_by))}|{c.source_doc_id or ''}"
                   for c in chunks)
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:32]


def provision_info(corpus, provision_id: str, *, baseline: str | None = None,
                   since: datetime | date | None = None) -> tuple[str, bool, str] | None:
    """-> (trích dẫn, đã thay đổi kể từ lúc theo dõi, dấu vân tay hiện tại) hoặc None nếu không có trong kho công khai.

    "Đã thay đổi" so với dấu vân tay lưu lúc tạo theo dõi (`baseline`); theo dõi cũ chưa có dấu này thì so ngày thay
    đổi với ngày tạo (`since`): sửa đổi đã có từ trước khi theo dõi không bị báo lại. Không có cả hai: chưa đổi.
    """
    chunks = _provision_chunks(corpus, provision_id)
    if not chunks:
        return None
    fp = provision_fingerprint(chunks)
    if baseline:
        changed = fp != baseline
    elif since is not None:
        day = since.date() if isinstance(since, datetime) else since
        changed = any(d > day for d in _change_dates(corpus, chunks))
    else:
        changed = False
    base = next((c for c in chunks if c.provision_id == provision_id), chunks[0])
    return base.citation, changed, fp


@router.get("")
async def list_watches(request: Request, auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    async with st.db.tenant_tx(auth.org_id) as conn:
        rows = await conn.fetch("SELECT provision_id, created_at, notified_at, baseline FROM provision_watches "
                                "WHERE user_id = $1 ORDER BY created_at DESC", auth.user_id)
    out = []
    for r in rows:
        info = provision_info(st.rag.pipeline.corpus, r["provision_id"], baseline=r["baseline"], since=r["created_at"])
        out.append({"provision_id": r["provision_id"], "citation": info[0] if info else r["provision_id"],
                    "created_at": r["created_at"], "changed": bool(info and info[1]) or r["notified_at"] is not None})
    return out


@router.post("", status_code=201)
async def add_watch(body: WatchIn, request: Request,
                    auth: AuthContext = Depends(watch_feature)):
    st = request.app.state
    info = provision_info(st.rag.pipeline.corpus, body.provision_id)
    if info is None:
        raise not_found("err.provisionNotFound")
    async with st.db.tenant_tx(auth.org_id) as conn:
        # Ghi dấu vân tay trạng thái hiện tại: chỉ thay đổi SAU thời điểm này mới được báo.
        row = await conn.fetchrow(
            "INSERT INTO provision_watches (user_id, org_id, provision_id, baseline) VALUES ($1, $2, $3, $4) "
            "ON CONFLICT (user_id, provision_id) DO UPDATE SET baseline = COALESCE(provision_watches.baseline, "
            "EXCLUDED.baseline) RETURNING created_at, notified_at, baseline",
            auth.user_id, auth.org_id, body.provision_id, info[2])
    changed = info[2] != row["baseline"] or row["notified_at"] is not None
    return {"provision_id": body.provision_id, "citation": info[0], "changed": changed}


@router.delete("/{provision_id:path}", status_code=204)
async def delete_watch(provision_id: str, request: Request, auth: AuthContext = Depends(get_auth)):
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        await conn.execute("DELETE FROM provision_watches WHERE user_id = $1 AND provision_id = $2", auth.user_id,
                           provision_id)
    return Response(status_code=204)
