"""API công khai (gói Business): POST /api/v1/ask với Authorization: Bearer lq_live_..."""
from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from apps.api.billing import entitlements
from apps.api.deps import AuthContext, get_principal
from apps.api.errors import ApiError, forbidden, plan_required
from apps.api.routes.chat import (
    NO_CHARGE_STATUSES,
    check_question,
    client_final,
    enforce_limits,
    record_usage,
    run_pipeline,
)
from core.conversation.memory import ConversationState

router = APIRouter(tags=["public-api"])


class AskIn(BaseModel):
    question: str = Field(max_length=20000)
    as_of_date: date | None = None


@router.post("/ask")
async def ask(body: AskIn, request: Request, auth: AuthContext = Depends(get_principal)):
    if auth.is_api_key and "chat" not in auth.scopes:
        raise forbidden("API key không có quyền 'chat'.")
    if not await entitlements.can(auth.org_id, "api_keys"):
        raise plan_required("api_keys", "API công khai có trong gói Business.")
    question = check_question(request, body.question)
    ents = await enforce_limits(request, auth)
    state = ConversationState(session_id=str(uuid.uuid4()))
    if body.as_of_date:
        state.as_of_date = body.as_of_date.isoformat()
    final = None
    try:
        async for ev in run_pipeline(request, auth, ents, question, state):
            if ev.get("type") == "final":
                final = ev
    except Exception as exc:
        await request.app.state.quota.refund(auth.org_id)
        raise ApiError(500, "internal_error", "Đã có lỗi khi tạo câu trả lời. Vui lòng thử lại.") from exc
    await record_usage(request.app.state, auth, final)
    if final.get("status") in NO_CHARGE_STATUSES:
        await request.app.state.quota.refund(auth.org_id)
    return client_final(final, str(uuid.uuid4()))
