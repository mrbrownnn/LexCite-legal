"""Hội thoại và hỏi đáp (SSE).

Luồng một câu hỏi: kiểm tra giới hạn tốc độ + hạn mức (trước khi stream, lỗi trả JSON) -> lưu câu hỏi ->
chạy pipeline trong một task riêng (câu trả lời vẫn được lưu nếu người dùng đóng tab) -> stream sự kiện ->
lưu câu trả lời (payload = sự kiện final), trạng thái hội thoại và usage_events.
"""
from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time
import uuid
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from apps.api import rag_traces
from apps.api.billing import entitlements
from apps.api.deps import AuthContext, get_auth
from apps.api.ephemeral import ephemeral_owner
from apps.api.errors import ApiError, not_found, plan_required, validation
from apps.api.i18n import LOCALES, catalog, request_locale, tr, user_locale
from apps.api.metrics import JOB_SECONDS, LLM_COST_CAP_HITS, PII_MASKED, count_error
from apps.api.middleware.quota import NO_CHARGE_STATUSES, VN_TZ, day_key, next_reset
from apps.api.pii import mask_for_llm
from apps.api.routes import eph_chat
from apps.api.writebehind import usage_event
from core import telemetry
from core.conversation.memory import ConversationState
from core.text.lang import detect_lang

log = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])

DEFAULT_TITLE_KEY = "chat.newConversation"
LEGACY_DEFAULT_TITLE = "Cuộc trò chuyện mới"   # giá trị mặc định của cột conversations.title (migration 001)
Lang = Literal["vi", "en"]


def default_titles() -> set[str]:
    return {LEGACY_DEFAULT_TITLE} | {catalog.tr(DEFAULT_TITLE_KEY, loc) for loc in LOCALES}


TITLE_MAX = 200  # cùng giới hạn với đổi tên thủ công (ConvPatch)


def title_from_question(question: str) -> str:
    """Tiêu đề hội thoại từ câu hỏi đầu tiên: giữ nguyên câu (gộp khoảng trắng), không cắt cứng kèm "…".
    Giao diện tự rút gọn bằng CSS (ellipsis) và hiện đủ trong tooltip. Câu rất dài mới bị giới hạn ở TITLE_MAX,
    cắt ở ranh giới từ."""
    t = " ".join(question.split())
    if len(t) <= TITLE_MAX:
        return t
    cut = t[:TITLE_MAX]
    return cut[: cut.rfind(" ")] if " " in cut[TITLE_MAX // 2:] else cut


CLIENT_HIDDEN = {"type", "trace", "usage", "obs", "security"}  # obs: quan sát nội bộ; security: lý do chặn injection


class ConvIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ConvPatch(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class AskIn(BaseModel):
    content: str = Field(default="", max_length=20000)
    as_of_date: date | None = None
    edit_message_id: UUID | None = None
    regenerate: bool = False
    lang: Lang | None = None   # ngôn ngữ trả lời; mặc định: nhận diện câu hỏi, dùng locale nếu không rõ


class FeedbackIn(BaseModel):
    value: Literal[1, -1]
    note: str | None = Field(default=None, max_length=2000)


# ---------------------------------------------------------------------- giới hạn
def _buckets(auth: AuthContext, ents: dict) -> list[tuple[str, int]]:
    rate = int(ents.get("rate_per_minute") or 1)
    if auth.is_api_key:
        return [(f"key:{auth.api_key_id}", auth.key_rate_limit or rate), (f"org:{auth.org_id}", rate * 10)]
    return [(f"user:{auth.user_id}", rate), (f"org:{auth.org_id}", rate * 10)]


async def enforce_limits(request: Request, auth: AuthContext) -> dict:
    """Rate limit (token bucket) + hạn mức ngày. Trả về quyền lợi của tổ chức."""
    st = request.app.state
    ents = await entitlements.service().all_for(auth.org_id)
    await st.ratelimiter.enforce(request, _buckets(auth, ents))
    await st.quota.consume(auth.org_id, ents.get("questions_per_day"))
    return ents


async def charge_fallback(st, auth: AuthContext) -> None:
    """Câu trả lời dùng model dự phòng (lớn): trừ thêm FALLBACK_COST_WEIGHT - 1 lượt ở bucket người dùng/tổ chức."""
    extra = int(st.settings.FALLBACK_COST_WEIGHT) - 1
    if extra <= 0:
        return
    ents = await entitlements.service().all_for(auth.org_id)
    for key, limit in _buckets(auth, ents):
        await st.ratelimiter.debit(key, limit, extra)


async def allow_fallback(request: Request, auth: AuthContext, ents: dict) -> bool:
    """Gói có fallback_model luôn được sinh lại bằng model lớn. Gói khác chỉ được khi tổng chi phí LLM hôm nay
    của cả hệ thống còn dưới LLM_DAILY_COST_CAP_USD."""
    if ents.get("fallback_model"):
        return True
    st = request.app.state
    return await st.quota.cost_today() < st.settings.LLM_DAILY_COST_CAP_USD


_cap_logged: set[tuple[str, str]] = set()


async def cost_gate(request: Request, path: str, *, reject: bool = False,
                    error: tuple[str, str] = ("llm_budget_exhausted", "err.llmBudgetExhausted"), **extra) -> bool:
    """Trần chi phí LLM toàn hệ thống trong ngày (LLM_DAILY_COST_CAP_USD), áp dụng cho mọi đường hỏi đáp.

    Chưa chạm trần -> False. Chạm trần -> True (trả lời chế độ chỉ tra cứu, không gọi LLM) khi
    LLM_COST_CAP_MODE=retrieval_only, hoặc 503 khi `reject` / LLM_COST_CAP_MODE=reject. Gọi trước khi stream.
    """
    st = request.app.state
    cap = st.settings.LLM_DAILY_COST_CAP_USD
    spent = await st.quota.cost_today()
    if spent < cap:
        return False
    action = "reject" if reject or st.settings.LLM_COST_CAP_MODE == "reject" else "retrieval_only"
    LLM_COST_CAP_HITS.labels(path, action).inc()
    if (day_key(), path) not in _cap_logged:  # một dòng log mỗi đường mỗi ngày (metric đếm từng lần)
        _cap_logged.add((day_key(), path))
        log.warning("LLM daily cost cap reached: spent=%.2f cap=%.2f path=%s action=%s", spent, cap, path, action)
    if action == "reject":
        retry = max(1, int((next_reset() - datetime.now(VN_TZ)).total_seconds()))
        raise ApiError(503, error[0], error[1], headers={"Retry-After": str(retry)}, **extra)
    return True


def llm_question(text: str) -> str:
    """Câu hỏi đưa vào pipeline (và mọi LLM phía sau): đã che CCCD/CMND, SĐT, email, số tài khoản.
    Bản gốc chỉ nằm trong lịch sử hội thoại của chính người dùng."""
    masked, counts = mask_for_llm(text)
    for kind, n in counts.items():
        PII_MASKED.labels(kind).inc(n)
    return masked


def check_question(request: Request, text: str) -> str:
    text = (text or "").strip()
    limit = request.app.state.settings.MAX_QUESTION_CHARS
    if not text:
        raise validation("err.questionEmpty")
    if len(text) > limit:
        raise validation("err.questionTooLong", params={"max": limit}, max_chars=limit)
    return text


def client_final(final: dict, message_id: str) -> dict:
    return {k: v for k, v in final.items() if k not in CLIENT_HIDDEN} | {"message_id": message_id}


def usage_from_final(final: dict, **ids) -> dict:
    usage = final.get("usage") or []
    model = next((u["model"] for u in reversed(usage) if u.get("purpose", "").startswith("answer")),
                 usage[-1]["model"] if usage else None)
    return usage_event(status=final.get("status", "ok"), model=model,
                       input_tokens=sum(int(u.get("input_tokens", 0)) + int(u.get("cache_read_tokens", 0))
                                        for u in usage),
                       output_tokens=sum(int(u.get("output_tokens", 0)) for u in usage),
                       cost_usd=float(final.get("cost_usd") or 0), latency_ms=int(final.get("latency_ms") or 0),
                       **ids)


def used_fallback(final: dict) -> bool:
    return any(u.get("purpose") == "answer_fallback" for u in final.get("usage") or [])


async def record_usage(st, auth: AuthContext, final: dict, conversation_id=None, owner: str | None = None) -> None:
    """usage_events đi qua write-behind (gom lô); tài khoản chưa xác minh: giữ trong Redis tới khi xác minh."""
    ev = usage_from_final(final, org_id=auth.org_id, user_id=auth.user_id, api_key_id=auth.api_key_id,
                          conversation_id=conversation_id)
    if owner:
        await st.ephemeral.add_usage(owner, ev)
    else:
        await st.writebehind.enqueue("usage", ev)
    await st.quota.add_cost(auth.org_id, ev["cost_usd"])
    if used_fallback(final):
        await charge_fallback(st, auth)


async def run_pipeline(request: Request, auth: AuthContext, ents: dict, question: str, state: ConversationState,
                       lang: str = "vi", retrieval_only: bool = False):
    st = request.app.state
    private = None
    if (ents.get("private_docs") or 0) != 0:
        private = await st.rag.private_index(st.db, auth.org_id)
    question = llm_question(question)
    if retrieval_only:
        async for ev in st.rag.pipeline.answer_retrieval_only(question, state, today=datetime.now(VN_TZ).date(),
                                                              private=private, lang=lang):
            yield ev
        return
    fallback = await allow_fallback(request, auth, ents)
    async for ev in st.rag.pipeline.answer(question, state, today=datetime.now(VN_TZ).date(), private=private,
                                           allow_fallback=fallback, lang=lang):
        yield ev


async def invalidate_share(request: Request, token: str | None) -> None:
    if token:
        await request.app.state.cache.invalidate("share", token)


# ---------------------------------------------------------------------- hội thoại
async def _get_conv(conn, conv_id, auth: AuthContext):
    row = await conn.fetchrow("SELECT id, title, state, share_token, updated_at FROM conversations "
                              "WHERE id = $1 AND user_id = $2", conv_id, auth.user_id)
    if row is None:
        raise not_found("err.conversationNotFound")
    return row


def message_public(m) -> dict:
    return {"id": str(m["id"]), "role": m["role"], "content": m["content"], "payload": m["payload"],
            "feedback": m["feedback"], "lang": m["lang"], "created_at": m["created_at"]}


@router.get("/conversations")
async def list_conversations(request: Request, auth: AuthContext = Depends(get_auth), limit: int = Query(100, le=500)):
    if owner := await ephemeral_owner(request, auth):
        return (await request.app.state.ephemeral.list(owner))[:limit]
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        rows = await conn.fetch("SELECT id, title, updated_at FROM conversations WHERE user_id = $1 "
                                "ORDER BY updated_at DESC LIMIT $2", auth.user_id, limit)
    return [{"id": str(r["id"]), "title": r["title"], "updated_at": r["updated_at"]} for r in rows]


@router.post("/conversations", status_code=201)
async def create_conversation(body: ConvIn, request: Request, auth: AuthContext = Depends(get_auth)):
    if owner := await ephemeral_owner(request, auth):
        return eph_chat.conv_summary(await request.app.state.ephemeral.create(
            owner, body.title, tr(DEFAULT_TITLE_KEY, request_locale(request))))
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        r = await conn.fetchrow("INSERT INTO conversations (org_id, user_id, title) VALUES ($1, $2, $3) "
                                "RETURNING id, title, updated_at", auth.org_id, auth.user_id,
                                (body.title or "").strip() or tr(DEFAULT_TITLE_KEY, request_locale(request)))
    return {"id": str(r["id"]), "title": r["title"], "updated_at": r["updated_at"]}


@router.get("/conversations/{conv_id}")
async def get_conversation(conv_id: UUID, request: Request, auth: AuthContext = Depends(get_auth)):
    if owner := await ephemeral_owner(request, auth):
        return await eph_chat.get_conversation(request.app.state.ephemeral, owner, conv_id)
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        conv = await _get_conv(conn, conv_id, auth)
        msgs = await conn.fetch("SELECT id, role, content, payload, feedback, lang, created_at FROM messages "
                                "WHERE conversation_id = $1 AND NOT superseded ORDER BY created_at, role DESC", conv_id)
    return {"id": str(conv["id"]), "title": conv["title"], "messages": [message_public(m) for m in msgs]}


@router.patch("/conversations/{conv_id}")
async def patch_conversation(conv_id: UUID, body: ConvPatch, request: Request, auth: AuthContext = Depends(get_auth)):
    if owner := await ephemeral_owner(request, auth):
        return await eph_chat.patch_title(request.app.state.ephemeral, owner, conv_id, body.title)
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        conv = await _get_conv(conn, conv_id, auth)
        r = await conn.fetchrow("UPDATE conversations SET title = $2, updated_at = now() WHERE id = $1 "
                                "RETURNING id, title, updated_at", conv_id, body.title.strip())
    await invalidate_share(request, conv["share_token"])
    return {"id": str(r["id"]), "title": r["title"], "updated_at": r["updated_at"]}


@router.delete("/conversations/{conv_id}", status_code=204)
async def delete_conversation(conv_id: UUID, request: Request, auth: AuthContext = Depends(get_auth)):
    if owner := await ephemeral_owner(request, auth):
        await eph_chat.delete_conversation(request.app.state.ephemeral, owner, conv_id)
        return Response(status_code=204)
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        conv = await _get_conv(conn, conv_id, auth)
        await conn.execute("DELETE FROM conversations WHERE id = $1", conv_id)
    await invalidate_share(request, conv["share_token"])
    return Response(status_code=204)


@router.post("/conversations/{conv_id}/share")
async def share_conversation(conv_id: UUID, request: Request, auth: AuthContext = Depends(get_auth)):
    if await ephemeral_owner(request, auth):
        raise eph_chat.unverified_error("share")
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        conv = await _get_conv(conn, conv_id, auth)
        token = conv["share_token"]
        if not token:
            token = secrets.token_urlsafe(18)
            await conn.execute("UPDATE conversations SET share_token = $2 WHERE id = $1", conv_id, token)
    return {"url": f"{request.app.state.settings.WEB_URL}/share/{token}", "token": token}


@router.delete("/conversations/{conv_id}/share", status_code=204)
async def unshare_conversation(conv_id: UUID, request: Request, auth: AuthContext = Depends(get_auth)):
    if await ephemeral_owner(request, auth):
        raise eph_chat.unverified_error("share")
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        conv = await _get_conv(conn, conv_id, auth)
        await conn.execute("UPDATE conversations SET share_token = NULL WHERE id = $1", conv_id)
    await invalidate_share(request, conv["share_token"])
    return Response(status_code=204)


@router.post("/messages/{message_id}/feedback", status_code=204)
async def feedback(message_id: UUID, body: FeedbackIn, request: Request, auth: AuthContext = Depends(get_auth)):
    if await ephemeral_owner(request, auth):
        raise eph_chat.unverified_error("feedback")
    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        n = await conn.fetchval(
            "UPDATE messages m SET feedback = $2, feedback_note = $3 FROM conversations c "
            "WHERE m.id = $1 AND m.role = 'assistant' AND c.id = m.conversation_id AND c.user_id = $4 RETURNING m.id",
            message_id, body.value, body.note, auth.user_id)
    if n is None:
        raise not_found("err.answerNotFound")
    await rag_traces.on_feedback(request.app.state, auth.org_id, message_id, body.value)
    return Response(status_code=204)


@router.get("/messages/{message_id}/export")
async def export_message(message_id: UUID, request: Request, format: Literal["pdf", "docx"] = "pdf",
                         auth: AuthContext = Depends(get_auth)):
    if await ephemeral_owner(request, auth):
        raise eph_chat.unverified_error("export")
    if not await entitlements.can(auth.org_id, "export"):
        raise plan_required("export", "err.planExport")
    from apps.api import exports

    lang = request_locale(request)

    async with request.app.state.db.tenant_tx(auth.org_id) as conn:
        m = await conn.fetchrow("SELECT m.conversation_id, m.payload, m.created_at FROM messages m "
                                "JOIN conversations c ON c.id = m.conversation_id "
                                "WHERE m.id = $1 AND m.role = 'assistant' AND c.user_id = $2", message_id, auth.user_id)
        if m is None:
            raise not_found("err.answerNotFound")
        q = await conn.fetchval("SELECT content FROM messages WHERE conversation_id = $1 AND role = 'user' "
                                "AND created_at <= $2 ORDER BY created_at DESC LIMIT 1", m["conversation_id"],
                                m["created_at"])
    final = m["payload"] or {}
    if format == "pdf":
        data, mime = await asyncio.to_thread(exports.export_pdf, q or "", final, lang), "application/pdf"
    else:
        data = await asyncio.to_thread(exports.export_docx, q or "", final, lang)
        mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(data, media_type=mime,
                    headers={"Content-Disposition":
                             f'attachment; filename="{tr("export.filename", lang)}-{str(message_id)[:8]}.{format}"'})


# ---------------------------------------------------------------------- hỏi đáp (SSE)
def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def rebuild_state(conv_id, rows, old: ConversationState | None) -> ConversationState:
    """Dựng lại trạng thái từ các tin nhắn còn hiệu lực (sau khi sửa câu hỏi / tạo lại câu trả lời)."""
    state = ConversationState(session_id=str(conv_id))
    if old is not None:
        state.as_of_date = old.as_of_date
    for r in rows:
        if r["role"] == "user":
            state.add_user(llm_question(r["content"]))
        else:
            state.add_assistant(r["content"], list((r["payload"] or {}).get("citations") or []))
    return state


@router.post("/conversations/{conv_id}/messages")
async def ask(conv_id: UUID, body: AskIn, request: Request, auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    if owner := await ephemeral_owner(request, auth):
        return await ask_ephemeral(request, auth, owner, conv_id, body)
    async with st.db.tenant_tx(auth.org_id) as conn:
        conv = await _get_conv(conn, conv_id, auth)
        old_state = ConversationState.from_json(json.dumps(conv["state"])) if conv["state"] else None
        edit_from = None
        if body.regenerate:
            last = await conn.fetchrow("SELECT id, content, created_at, lang FROM messages WHERE conversation_id = $1 "
                                       "AND role = 'user' AND NOT superseded ORDER BY created_at DESC LIMIT 1", conv_id)
            if last is None:
                raise validation("err.nothingToRegenerate")
            question, edit_from = last["content"], last
        elif body.edit_message_id:
            edit_from = await conn.fetchrow("SELECT id, content, created_at FROM messages WHERE id = $1 "
                                            "AND conversation_id = $2 AND role = 'user' AND NOT superseded",
                                            body.edit_message_id, conv_id)
            if edit_from is None:
                raise not_found("err.questionNotFound")
            question = body.content
        else:
            question = body.content
        lang = body.lang or (edit_from["lang"] if body.regenerate else None)
        if lang is None:
            lang = detect_lang(question, fallback=await user_locale(conn, auth.user_id))
    question = check_question(request, question)
    degraded = await cost_gate(request, "chat")  # 503 (chế độ reject) trả JSON trước khi stream
    ents = await enforce_limits(request, auth)  # lỗi 429 trả JSON trước khi stream

    async with st.db.tenant_tx(auth.org_id) as conn:
        if edit_from is not None:
            await conn.execute("UPDATE messages SET superseded = true WHERE conversation_id = $1 AND created_at >= $2",
                               conv_id, edit_from["created_at"])
            rows = await conn.fetch("SELECT role, content, payload FROM messages WHERE conversation_id = $1 "
                                    "AND NOT superseded ORDER BY created_at", conv_id)
            state = rebuild_state(conv_id, rows, old_state)
        else:
            state = old_state or ConversationState(session_id=str(conv_id))
        if body.as_of_date:
            state.as_of_date = body.as_of_date.isoformat()
        user_msg_id = await conn.fetchval(
            "INSERT INTO messages (conversation_id, org_id, role, content, lang, created_at) "
            "VALUES ($1, $2, 'user', $3, $4, clock_timestamp()) RETURNING id", conv_id, auth.org_id, question, lang)
        title = conv["title"]
        if title in default_titles():
            title = title_from_question(question)
        await conn.execute("UPDATE conversations SET title = $2, lang = $3, updated_at = now() WHERE id = $1",
                           conv_id, title, lang)

    queue: asyncio.Queue[str | None] = asyncio.Queue()
    assistant_id = str(uuid.uuid4())

    async def produce() -> None:
        final = None
        t_task = time.perf_counter()
        try:
            await queue.put(sse("user_message", {"id": str(user_msg_id)}))
            async for ev in run_pipeline(request, auth, ents, question, state, lang, retrieval_only=degraded):
                typ = ev.get("type")
                if typ == "final":
                    final = ev
                    break
                await queue.put(sse(typ, {k: v for k, v in ev.items() if k != "type"}))
            if final is None:
                raise RuntimeError("pipeline kết thúc mà không có sự kiện final")
            payload = client_final(final, assistant_id)
            async with st.db.tenant_tx(auth.org_id) as conn:
                await conn.execute(
                    "INSERT INTO messages (id, conversation_id, org_id, role, content, payload, lang, created_at) "
                    "VALUES ($1, $2, $3, 'assistant', $4, $5, $6, clock_timestamp())",
                    assistant_id, conv_id, auth.org_id, final.get("answer", ""), payload, lang)
                await conn.execute("UPDATE conversations SET state = $2, updated_at = now() WHERE id = $1",
                                   conv_id, json.loads(state.to_json()))
            await record_usage(st, auth, final, conv_id)
            await invalidate_share(request, conv["share_token"])
            if final.get("status") in NO_CHARGE_STATUSES:
                await st.quota.refund(auth.org_id)
            await queue.put(sse("final", client_final(final, assistant_id)))
            await rag_traces.save(st, rag_traces.build_row(
                final, status=final.get("status", "ok"), org_id=auth.org_id, user_id=auth.user_id,
                conversation_id=conv_id, message_id=assistant_id, question=question))
        except Exception as exc:
            log.exception("lỗi khi trả lời")
            await count_error(st.redis)
            if final is None:
                await st.quota.refund(auth.org_id)
            await queue.put(sse("error", {"error": "internal_error",
                                          "message": tr("err.answerFailed", lang),
                                          "trace_id": telemetry.trace_id_hex()}))
            await rag_traces.save(st, rag_traces.build_row(
                final, status="error", org_id=auth.org_id, user_id=auth.user_id, conversation_id=conv_id,
                question=question, obs=getattr(exc, "rag_obs", None) or {"trace_id": telemetry.trace_id_hex()}))
        finally:
            JOB_SECONDS.labels("chat_answer").observe(time.perf_counter() - t_task)
            await queue.put(None)

    task = asyncio.create_task(produce())
    st.background.add(task)
    task.add_done_callback(st.background.discard)

    async def stream():
        while True:
            item = await queue.get()
            if item is None:
                break
            yield item

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def ask_ephemeral(request: Request, auth: AuthContext, owner: str, conv_id, body: AskIn):
    """Tài khoản chưa xác minh email: cùng giới hạn/hạn mức như thường, nhưng hội thoại và usage chỉ ở Redis."""
    st = request.app.state
    ents: dict = {}

    async def enforce() -> bool:
        degraded = await cost_gate(request, "chat")
        ents.update(await enforce_limits(request, auth))
        return degraded

    async def on_final(final: dict, cid: str) -> None:
        await record_usage(st, auth, final, cid, owner=owner)

    async def refund() -> None:
        await st.quota.refund(auth.org_id)

    async with st.db.tx() as conn:
        locale = await user_locale(conn, auth.user_id)
    return await eph_chat.ask(request, st.ephemeral, owner, conv_id, body, check_question=check_question,
                              enforce=enforce, on_final=on_final, refund=refund, locale=locale, allow_fallback=False)
