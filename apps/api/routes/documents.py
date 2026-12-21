"""Tài liệu riêng của tổ chức (không tin cậy): tải lên, liệt kê, duyệt, xóa.

Tài liệu có đoạn nghi chèn lệnh (core.security) được lưu ở trạng thái `pending`: người tải lên nhận cảnh báo trong
phản hồi, và tài liệu chỉ được dùng để trả lời sau khi quản trị tổ chức (owner/admin) duyệt (`approved`).
"""
from __future__ import annotations

import asyncio
import io
import logging
import secrets
from pathlib import PurePath
from typing import Literal

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile
from pydantic import BaseModel

from apps.api.audit import audit
from apps.api.billing import entitlements
from apps.api.deps import AuthContext, client_ip, get_auth, require_role
from apps.api.errors import ApiError, not_found, plan_required, validation
from apps.api.i18n import request_locale, tr
from core.store.postgres import delete_org_chunks

log = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])
org_admin = require_role("owner", "admin")

ALLOWED = {".txt", ".md", ".html", ".htm", ".pdf", ".docx"}
MAX_TEXT_CHARS = 2_000_000


def extract_text(filename: str, data: bytes) -> str:
    ext = PurePath(filename).suffix.lower()
    if ext in (".txt", ".md"):
        return data.decode("utf-8", errors="replace")
    if ext in (".html", ".htm"):
        from core.ingest.html_to_text import html_to_text

        return html_to_text(data.decode("utf-8", errors="replace"))
    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n".join((p.extract_text() or "") for p in reader.pages[:500])
    if ext == ".docx":
        from docx import Document

        return "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)
    raise ValueError(ext)


def _doc_out(r, chunks: int) -> dict:
    return {"doc_id": r["doc_id"], "title": r["title"], "chunks": chunks,
            "injection_score": round(float(r["injection_score"] or 0), 3), "review_status": r["review_status"],
            "created_at": r["updated_at"]}


@router.get("")
async def list_documents(request: Request, auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    async with st.db.tenant_tx(auth.org_id) as conn:
        rows = await conn.fetch("SELECT doc_id, title, updated_at, injection_score, review_status FROM legal_documents "
                                "WHERE org_id = $1 ORDER BY updated_at DESC", auth.org_id)
        counts = {r["doc_id"]: r["n"] for r in await conn.fetch(
            "SELECT doc_id, count(*) AS n FROM legal_chunks WHERE org_id = $1 GROUP BY doc_id", auth.org_id)}
    return [_doc_out(r, counts.get(r["doc_id"], 0)) for r in rows]


@router.post("", status_code=201)
async def upload_document(request: Request, file: UploadFile = File(...), auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    max_docs = await entitlements.limit(auth.org_id, "private_docs")
    if max_docs is not None and max_docs <= 0:
        raise plan_required("private_docs", "err.planPrivateDocs")
    filename = PurePath(file.filename or "tai-lieu.txt").name[:200]
    if PurePath(filename).suffix.lower() not in ALLOWED:
        raise validation("err.fileTypeUnsupported")
    max_bytes = st.settings.MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ApiError(413, "payload_too_large", "err.fileTooLarge", params={"mb": st.settings.MAX_UPLOAD_MB})
    try:
        text = await asyncio.to_thread(extract_text, filename, data)
    except Exception as exc:
        raise validation("err.fileUnreadable") from exc
    text = text.replace("\x00", "")[:MAX_TEXT_CHARS]
    if len(text.strip()) < 20:
        raise validation("err.fileNoText")
    title = PurePath(filename).stem[:200] or "Tài liệu"
    doc_id = "u-" + secrets.token_hex(6)
    # Cắt + chấm điểm + embed một lần, ngoài transaction; chunk + embedding lưu cùng transaction với văn bản nên mọi
    # replica thấy ngay và không cần embed lại.
    prepared = await asyncio.to_thread(st.rag.prepare_document, text, doc_id, title)
    # Tài liệu có đoạn nghi chèn lệnh (prompt injection) không được dùng để trả lời cho tới khi quản trị tổ chức duyệt.
    review_status = "pending" if prepared.flagged else "approved"
    async with st.db.tenant_tx(auth.org_id) as conn:
        # Khóa theo tổ chức để đếm hạn mức không bị vượt khi tải song song.
        await conn.execute("SELECT pg_advisory_xact_lock(hashtext($1))", f"docs:{auth.org_id}")
        n = await conn.fetchval("SELECT count(*) FROM legal_documents WHERE org_id = $1", auth.org_id)
        if max_docs is not None and n >= max_docs:
            raise plan_required("private_docs", "err.planPrivateDocsLimit", max=max_docs)
        await conn.execute(
            "INSERT INTO legal_documents (doc_id, org_id, title, doc_type, status, raw_text, source_url, "
            "injection_score, review_status) VALUES ($1, $2, $3, 'Khác', 'Còn hiệu lực', $4, '', $5, $6)",
            doc_id, auth.org_id, title, text, prepared.injection_score, review_status)
        await st.rag.store_document(conn, auth.org_id, prepared)
        await audit(conn, "document_upload", user_id=auth.user_id, org_id=auth.org_id, ip=client_ip(request),
                    doc_id=doc_id, bytes=len(data), flagged_chunks=prepared.flagged, review_status=review_status)
    warning = None
    if prepared.flagged:
        log.warning("uploaded document %s has %d chunk(s) flagged for prompt injection (max %.2f): pending review",
                    doc_id, prepared.flagged, prepared.injection_score)
        warning = {"code": "prompt_injection_suspected",
                   "message": tr("documents.injectionWarning", request_locale(request), count=prepared.flagged)}
    st.rag.invalidate(auth.org_id)
    return {"doc_id": doc_id, "title": title, "chunks": prepared.chunks, "flagged_chunks": prepared.flagged,
            "injection_score": round(prepared.injection_score, 3), "review_status": review_status,
            "warning": warning}


class ReviewIn(BaseModel):
    action: Literal["approve", "reject"]


@router.post("/{doc_id}/review")
async def review_document(doc_id: str, body: ReviewIn, request: Request, auth: AuthContext = Depends(org_admin)):
    """Quản trị tổ chức duyệt (dùng để trả lời) hoặc từ chối tài liệu bị nghi chèn lệnh."""
    st = request.app.state
    status = "approved" if body.action == "approve" else "rejected"
    async with st.db.tenant_tx(auth.org_id) as conn:
        row = await conn.fetchrow(
            "UPDATE legal_documents SET review_status = $3, reviewed_by = $4, reviewed_at = now(), updated_at = now() "
            "WHERE doc_id = $1 AND org_id = $2 "
            "RETURNING doc_id, title, updated_at, injection_score, review_status", doc_id, auth.org_id, status,
            auth.user_id)
        if row is None:
            raise not_found("err.documentNotFound")
        chunks = await conn.fetchval("SELECT count(*) FROM legal_chunks WHERE org_id = $1 AND doc_id = $2",
                                     auth.org_id, doc_id)
        await audit(conn, "document_review", user_id=auth.user_id, org_id=auth.org_id, ip=client_ip(request),
                    doc_id=doc_id, review_status=status)
    st.rag.invalidate(auth.org_id)
    return _doc_out(row, chunks)


@router.delete("/{doc_id}", status_code=204)
async def delete_document(doc_id: str, request: Request, auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    async with st.db.tenant_tx(auth.org_id) as conn:
        n = await conn.fetchval("DELETE FROM legal_documents WHERE doc_id = $1 AND org_id = $2 RETURNING doc_id",
                                doc_id, auth.org_id)
        if n is None:
            raise not_found("err.documentNotFound")
        await delete_org_chunks(conn, [doc_id], org_id=auth.org_id)
        await audit(conn, "data_deletion", user_id=auth.user_id, org_id=auth.org_id, ip=client_ip(request),
                    kind="document", doc_id=doc_id)
    st.rag.invalidate(auth.org_id)
    return Response(status_code=204)
