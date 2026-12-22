"""API công khai (gói Business): POST /api/v1/ask với Authorization: Bearer lq_live_..."""
from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from apps.api import rag_traces
from apps.api.billing import entitlements
from apps.api.deps import AuthContext, get_principal
from apps.api.errors import ApiError, forbidden, plan_required
from apps.api.i18n import request_locale
from apps.api.routes.chat import (
    NO_CHARGE_STATUSES,
    check_question,
    client_final,
    cost_gate,
    enforce_limits,
    record_usage,
    run_pipeline,
)
from core.conversation.memory import ConversationState
from core.text.lang import detect_lang

router = APIRouter(tags=["public-api"])


class AskIn(BaseModel):
    question: str = Field(max_length=20000)
    as_of_date: date | None = None
    lang: Literal["vi", "en"] | None = None   # mặc định: nhận diện câu hỏi, dùng locale nếu không rõ


@router.post("/ask")
async def ask(body: AskIn, request: Request, auth: AuthContext = Depends(get_principal)):
    if auth.is_api_key and "chat" not in auth.scopes:
        raise forbidden("err.apiKeyNoChatScope")
    if not await entitlements.can(auth.org_id, "api_keys"):
        raise plan_required("api_keys", "err.planPublicApi")
    question = check_question(request, body.question)
    await cost_gate(request, "api", reject=True)  # API: không trả câu trả lời rút gọn, luôn 503 khi chạm trần
    ents = await enforce_limits(request, auth)
    state = ConversationState(session_id=str(uuid.uuid4()))
    if body.as_of_date:
        state.as_of_date = body.as_of_date.isoformat()
    lang = body.lang or detect_lang(question, fallback=request_locale(request))
    final = None
    try:
        async for ev in run_pipeline(request, auth, ents, question, state, lang):
            if ev.get("type") == "final":
                final = ev
    except Exception as exc:
        await request.app.state.quota.refund(auth.org_id)
        await rag_traces.save(request.app.state, rag_traces.build_row(
            None, status="error", org_id=auth.org_id, user_id=auth.user_id, question=question, source="api",
            obs=getattr(exc, "rag_obs", None)))
        raise ApiError(500, "internal_error", "err.answerFailed") from exc
    await record_usage(request.app.state, auth, final)
    if final.get("status") in NO_CHARGE_STATUSES:
        await request.app.state.quota.refund(auth.org_id)
    await rag_traces.save(request.app.state, rag_traces.build_row(
        final, status=final.get("status", "ok"), org_id=auth.org_id, user_id=auth.user_id, question=question,
        source="api"))
    return client_final(final, str(uuid.uuid4()))
