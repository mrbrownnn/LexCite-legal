"""Hội thoại lưu trong Redis (apps/api/ephemeral.py) — dùng chung cho khách dùng thử và tài khoản chưa xác minh.

Giữ cùng hợp đồng API với hội thoại Postgres (apps/api/routes/chat.py) để giao diện không phải phân biệt.
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime

from fastapi.responses import StreamingResponse

from apps.api.ephemeral import EphemeralStore, now_iso
from apps.api.errors import ApiError, not_found, validation
from apps.api.i18n import tr
from apps.api.metrics import count_error
from apps.api.middleware.quota import NO_CHARGE_STATUSES, VN_TZ
from core import telemetry
from core.conversation.memory import ConversationState
from core.text.lang import detect_lang

log = logging.getLogger(__name__)


def unverified_error(feature: str) -> ApiError:
    return ApiError(403, "email_unverified", "err.emailUnverifiedFeature", feature=feature)


def conv_summary(c: dict) -> dict:
    return {"id": c["id"], "title": c["title"], "updated_at": c["updated_at"]}


def message_out(m: dict) -> dict:
    return {"id": m["id"], "role": m["role"], "content": m["content"], "payload": m.get("payload"),
            "feedback": None, "lang": m.get("lang"), "created_at": m["created_at"]}


async def get_or_404(store: EphemeralStore, owner: str, cid) -> dict:
    conv = await store.get(owner, str(cid))
    if conv is None:
        raise not_found("err.conversationNotFound")
    return conv


async def get_conversation(store: EphemeralStore, owner: str, cid) -> dict:
    conv = await get_or_404(store, owner, cid)
    msgs = [message_out(m) for m in conv["messages"] if not m.get("superseded")]
    return {"id": conv["id"], "title": conv["title"], "messages": msgs, "ephemeral": True}


async def patch_title(store: EphemeralStore, owner: str, cid, title: str) -> dict:
    conv = await get_or_404(store, owner, cid)
    conv["title"] = title.strip()[:200]
    await store.save(owner, conv)
    return conv_summary(conv)


async def delete_conversation(store: EphemeralStore, owner: str, cid) -> None:
    if not await store.delete(owner, str(cid)):
        raise not_found("err.conversationNotFound")


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


async def ask(request, store: EphemeralStore, owner: str, conv_id, body, *,
              check_question: Callable[[object, str], str],
              enforce: Callable[[], Awaitable[bool | None]],
              on_final: Callable[[dict, str], Awaitable[None]],
              refund: Callable[[], Awaitable[None]],
              locale: str = "vi",
              allow_fallback: bool = False) -> StreamingResponse:
    """Hỏi trong hội thoại Redis: cùng luồng sự kiện SSE với hội thoại Postgres."""
    from apps.api.routes.chat import (
        client_final,
        default_titles,
        llm_question,
        rebuild_state,
        title_from_question,
    )

    st = request.app.state
    cid = str(conv_id)
    conv = await get_or_404(store, owner, cid)
    active = [m for m in conv["messages"] if not m.get("superseded")]
    edit_idx = None
    if body.regenerate:
        users = [i for i, m in enumerate(active) if m["role"] == "user"]
        if not users:
            raise validation("err.nothingToRegenerate")
        edit_idx = users[-1]
        question = active[edit_idx]["content"]
    elif body.edit_message_id:
        found = [i for i, m in enumerate(active) if m["role"] == "user" and m["id"] == str(body.edit_message_id)]
        if not found:
            raise not_found("err.questionNotFound")
        edit_idx, question = found[0], body.content
    else:
        question = body.content
    question = check_question(request, question)
    lang = body.lang or (active[edit_idx].get("lang") if body.regenerate else None)
    if lang is None:
        lang = detect_lang(question, fallback=locale)
    store.check_room(conv)
    retrieval_only = bool(await enforce())  # 429/503 trả JSON trước khi stream; True = chạm trần chi phí LLM

    old_state = ConversationState.from_json(json.dumps(conv["state"])) if conv.get("state") else None
    if edit_idx is not None:
        dropped = {m["id"] for m in active[edit_idx:]}
        for m in conv["messages"]:
            if m["id"] in dropped:
                m["superseded"] = True
        state = rebuild_state(cid, active[:edit_idx], old_state)
    else:
        state = old_state or ConversationState(session_id=cid)
    if body.as_of_date:
        state.as_of_date = body.as_of_date.isoformat()
    user_msg = {"id": str(uuid.uuid4()), "role": "user", "content": question, "payload": None, "lang": lang,
                "created_at": now_iso(), "superseded": False}
    conv["messages"].append(user_msg)
    conv["lang"] = lang
    if conv["title"] in default_titles():
        conv["title"] = title_from_question(question)
    await store.save(owner, conv)

    queue: asyncio.Queue[str | None] = asyncio.Queue()
    assistant_id = str(uuid.uuid4())

    async def produce() -> None:
        final = None
        try:
            await queue.put(_sse("user_message", {"id": user_msg["id"]}))
            today, q = datetime.now(VN_TZ).date(), llm_question(question)
            events = (st.rag.pipeline.answer_retrieval_only(q, state, today=today, lang=lang) if retrieval_only
                      else st.rag.pipeline.answer(q, state, today=today, private=None,
                                                  allow_fallback=allow_fallback, lang=lang))
            async for ev in events:
                typ = ev.get("type")
                if typ == "final":
                    final = ev
                    break
                await queue.put(_sse(typ, {k: v for k, v in ev.items() if k != "type"}))
            if final is None:
                raise RuntimeError("pipeline kết thúc mà không có sự kiện final")
            payload = client_final(final, assistant_id)
            latest = await store.get(owner, cid) or conv  # có thể đã đổi tên trong lúc trả lời
            latest["messages"].append({"id": assistant_id, "role": "assistant", "content": final.get("answer", ""),
                                       "payload": payload, "lang": lang, "created_at": now_iso(),
                                       "superseded": False})
            latest["state"] = json.loads(state.to_json())
            await store.save(owner, latest)
            await on_final(final, cid)
            if final.get("status") in NO_CHARGE_STATUSES:
                await refund()
            await queue.put(_sse("final", payload))
        except Exception:
            log.exception("lỗi khi trả lời (hội thoại tạm)")
            await count_error(st.redis)
            if final is None:
                await refund()
            await queue.put(_sse("error", {"error": "internal_error", "message": tr("err.answerFailed", lang),
                                           "trace_id": telemetry.trace_id_hex()}))
        finally:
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
