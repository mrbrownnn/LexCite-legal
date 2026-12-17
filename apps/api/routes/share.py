"""Link chia sẻ công khai (chỉ đọc)."""
from __future__ import annotations

from fastapi import APIRouter, Request

from apps.api.errors import not_found
from apps.api.routes.chat import message_public

router = APIRouter(tags=["share"])


@router.get("/share/{token}")
async def get_shared(token: str, request: Request):
    if len(token) > 64:
        raise not_found("err.shareNotFound")
    db = request.app.state.db
    async with db.system_tx() as conn:
        conv = await conn.fetchrow("SELECT id, org_id, title FROM conversations WHERE share_token = $1", token)
    if conv is None:
        raise not_found("err.shareDisabled")
    async with db.tenant_tx(conv["org_id"]) as conn:
        msgs = await conn.fetch("SELECT id, role, content, payload, NULL::smallint AS feedback, lang, created_at "
                                "FROM messages "
                                "WHERE conversation_id = $1 AND NOT superseded ORDER BY created_at", conv["id"])
    return {"title": conv["title"], "messages": [message_public(m) for m in msgs]}
