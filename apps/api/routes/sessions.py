"""Danh sách thiết bị đăng nhập, thu hồi một hoặc tất cả."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from apps.api.auth.sessions import revoke_sessions, revoke_user_sessions
from apps.api.deps import AuthContext, get_auth
from apps.api.errors import not_found

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.get("")
async def list_sessions(request: Request, auth: AuthContext = Depends(get_auth)):
    async with request.app.state.db.tx() as conn:
        rows = await conn.fetch("SELECT id, user_agent, host(ip) AS ip, created_at, last_used_at FROM sessions "
                                "WHERE user_id = $1 AND revoked_at IS NULL AND expires_at > now() "
                                "ORDER BY last_used_at DESC", auth.user_id)
    return [{"id": str(r["id"]), "user_agent": r["user_agent"], "ip": r["ip"], "created_at": r["created_at"],
             "last_used_at": r["last_used_at"], "current": str(r["id"]) == auth.sid} for r in rows]


@router.delete("/{session_id}", status_code=204)
async def revoke_one(session_id: UUID, request: Request, auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    async with st.db.tx() as conn:
        owner = await conn.fetchval("SELECT user_id FROM sessions WHERE id = $1", session_id)
        if owner is None or str(owner) != auth.user_id:
            raise not_found("Không tìm thấy phiên đăng nhập.")
        await revoke_sessions(conn, st.redis, [str(session_id)], reason="user_revoked",
                              access_ttl=st.settings.ACCESS_TOKEN_TTL_SECONDS)
    return Response(status_code=204)


@router.delete("", status_code=204)
async def revoke_all(request: Request, auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    async with st.db.tx() as conn:
        await revoke_user_sessions(conn, st.redis, auth.user_id, reason="logout_all",
                                   access_ttl=st.settings.ACCESS_TOKEN_TTL_SECONDS)
    resp = Response(status_code=204)
    resp.delete_cookie("lq_refresh", path="/api/v1/auth")
    return resp
