"""Dùng thử không cần đăng ký: token khách ký HMAC (không có dòng DB), hội thoại và lượt hỏi chỉ ở Redis.

Header: `X-Guest-Token: <token từ POST /guest/session>`. Khách không có góp ý / xuất file / chia sẻ / tài liệu riêng.
Đăng ký hoặc đăng nhập kèm token (hoặc POST /guest/claim) để giữ lại hội thoại.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from apps.api.deps import AuthContext, client_ip, get_auth
from apps.api.ephemeral import claim_guest, issue_guest_token, parse_guest_token
from apps.api.errors import ApiError, not_found
from apps.api.i18n import request_locale, tr
from apps.api.net import ip_bucket
from apps.api.routes import eph_chat
from apps.api.routes.chat import (
    DEFAULT_TITLE_KEY,
    AskIn,
    ConvIn,
    ConvPatch,
    check_question,
    cost_gate,
    usage_from_final,
)

router = APIRouter(prefix="/guest", tags=["guest"])

GUEST_RATE_PER_MIN = 4  # câu hỏi mỗi phút cho một token khách


@dataclass
class Guest:
    gid: str
    ipb: str

    @property
    def owner(self) -> str:
        return f"g:{self.gid}"


def _enabled(request: Request) -> None:
    if not request.app.state.settings.GUEST_ENABLED:
        raise not_found("err.guestDisabled")


async def get_guest(request: Request) -> Guest:
    _enabled(request)
    st = request.app.state
    gid = parse_guest_token(st, request.headers.get("x-guest-token"))
    if gid is None:
        raise ApiError(401, "guest_token_invalid", "err.guestTokenInvalid")
    if await st.redis.get(f"guest:claimed:{gid}"):
        raise ApiError(401, "guest_claimed", "err.guestClaimed")
    return Guest(gid, ip_bucket(client_ip(request)))


async def _usage(request: Request, g: Guest) -> dict:
    st = request.app.state
    limit = st.settings.GUEST_QUESTIONS_PER_DAY
    remaining = await st.guest_quota.remaining(g.ipb, g.gid)
    return {"questions_per_day": limit, "used": limit - remaining, "remaining": remaining}


@router.post("/session", status_code=201)
async def create_session(request: Request):
    _enabled(request)
    st = request.app.state
    token, gid, exp = issue_guest_token(st)
    g = Guest(gid, ip_bucket(client_ip(request)))
    return JSONResponse({"guest_token": token, "expires_at": datetime.fromtimestamp(exp, UTC).isoformat(),
                         **await _usage(request, g)}, status_code=201, headers={"Cache-Control": "no-store"})


@router.get("/usage")
async def usage(request: Request, g: Guest = Depends(get_guest)):
    return await _usage(request, g)


@router.get("/conversations")
async def list_conversations(request: Request, g: Guest = Depends(get_guest)):
    return await request.app.state.ephemeral.list(g.owner)


@router.post("/conversations", status_code=201)
async def create_conversation(body: ConvIn, request: Request, g: Guest = Depends(get_guest)):
    return eph_chat.conv_summary(await request.app.state.ephemeral.create(
        g.owner, body.title, tr(DEFAULT_TITLE_KEY, request_locale(request))))


@router.get("/conversations/{conv_id}")
async def get_conversation(conv_id: UUID, request: Request, g: Guest = Depends(get_guest)):
    return await eph_chat.get_conversation(request.app.state.ephemeral, g.owner, conv_id)


@router.patch("/conversations/{conv_id}")
async def patch_conversation(conv_id: UUID, body: ConvPatch, request: Request, g: Guest = Depends(get_guest)):
    return await eph_chat.patch_title(request.app.state.ephemeral, g.owner, conv_id, body.title)


@router.post("/conversations/{conv_id}/messages")
async def ask(conv_id: UUID, body: AskIn, request: Request, g: Guest = Depends(get_guest)):
    st = request.app.state

    async def enforce() -> bool:
        degraded = await cost_gate(request, "guest", error=("guest_unavailable", "err.guestUnavailable"), signup=True)
        await st.ratelimiter.enforce(request, [(f"guest:{g.gid}", GUEST_RATE_PER_MIN)])
        await st.guest_quota.consume(g.ipb, g.gid)
        return degraded

    async def on_final(final: dict, cid: str) -> None:
        ev = usage_from_final(final, org_id=None, conversation_id=cid)
        await st.ephemeral.add_usage(g.owner, ev)
        await st.quota.add_cost("guest", ev["cost_usd"])

    async def refund() -> None:
        await st.guest_quota.refund(g.ipb, g.gid)

    return await eph_chat.ask(request, st.ephemeral, g.owner, conv_id, body, check_question=check_question,
                              enforce=enforce, on_final=on_final, refund=refund,
                              lang=body.lang or request_locale(request), allow_fallback=False)


class ClaimIn(BaseModel):
    guest_token: str = Field(max_length=300)


@router.post("/claim")
async def claim(body: ClaimIn, request: Request, auth: AuthContext = Depends(get_auth)):
    """Gắn hội thoại dùng thử vào tài khoản đang đăng nhập (giữ nguyên id hội thoại)."""
    ids = await claim_guest(request.app.state, body.guest_token, auth.user_id, auth.org_id)
    return {"conversation_ids": ids}
