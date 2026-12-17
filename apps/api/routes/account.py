"""Tài khoản: /me, đổi tên, đổi mật khẩu, xuất dữ liệu, xóa tài khoản."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from apps.api.audit import audit
from apps.api.auth import passwords
from apps.api.auth.sessions import deny_sids, revoke_user_sessions
from apps.api.billing import entitlements
from apps.api.deps import AuthContext, client_ip, get_auth
from apps.api.errors import ApiError, validation
from apps.api.i18n import request_locale, tr
from apps.api.routes.auth import USER_COLS, user_public

router = APIRouter(tags=["account"])


class PatchMe(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    locale: Literal["vi", "en"] | None = None


class ChangePassword(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


class DeleteMe(BaseModel):
    password: str = Field(default="", max_length=256)


async def org_public(conn, org_id, user_id) -> dict:
    row = await conn.fetchrow("SELECT o.id, o.name, o.personal, m.role FROM orgs o "
                              "JOIN memberships m ON m.org_id = o.id AND m.user_id = $2 WHERE o.id = $1", org_id, user_id)
    plan = await entitlements.service().plan_of(org_id)
    if row is None:
        return {"id": str(org_id), "name": "", "role": "member", "plan": plan, "personal": False}
    return {"id": str(row["id"]), "name": row["name"], "role": row["role"], "plan": plan, "personal": row["personal"]}


@router.get("/me")
async def me(request: Request, auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    async with st.db.tx() as conn:
        user = await conn.fetchrow(f"SELECT {USER_COLS} FROM users WHERE id = $1 AND disabled_at IS NULL", auth.user_id)
        if user is None:
            raise ApiError(401, "unauthorized", "err.accountGone")
        org = await org_public(conn, auth.org_id, auth.user_id)
    ents = await entitlements.service().all_for(auth.org_id)
    return {
        "user": user_public(user), "org": org, "entitlements": ents,
        "usage": {"questions_today": await st.quota.used_today(auth.org_id),
                  "questions_per_day": ents["questions_per_day"], "rate_per_minute": ents["rate_per_minute"],
                  "cost_today_usd": round(await st.quota.cost_today(auth.org_id), 6)},
    }


@router.patch("/me")
async def patch_me(body: PatchMe, request: Request, auth: AuthContext = Depends(get_auth)):
    """Đổi tên và/hoặc ngôn ngữ giao diện (locale: vi | en). Trường không gửi giữ nguyên."""
    name = body.name.strip() if body.name is not None else None
    if name == "":
        raise validation("err.validation")
    async with request.app.state.db.tx() as conn:
        user = await conn.fetchrow(f"UPDATE users SET name = COALESCE($2, name), locale = COALESCE($3, locale) "
                                   f"WHERE id = $1 RETURNING {USER_COLS}", auth.user_id, name, body.locale)
    return user_public(user)


@router.post("/me/change-password", status_code=204)
async def change_password(body: ChangePassword, request: Request, auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    async with st.db.tx() as conn:
        row = await conn.fetchrow("SELECT email, password_hash FROM users WHERE id = $1", auth.user_id)
        if row["password_hash"] and not passwords.verify_password(body.current_password, row["password_hash"]):
            raise ApiError(401, "invalid_credentials", "err.currentPasswordWrong")
        passwords.check_strength(body.new_password, row["email"])
        await conn.execute("UPDATE users SET password_hash = $2 WHERE id = $1", auth.user_id,
                           passwords.hash_password(body.new_password))
        await revoke_user_sessions(conn, st.redis, auth.user_id, reason="password_change",
                                   access_ttl=st.settings.ACCESS_TOKEN_TTL_SECONDS, except_sid=auth.sid)
        await audit(conn, "password_change", user_id=auth.user_id, org_id=auth.org_id, ip=client_ip(request))
    return Response(status_code=204)


@router.get("/me/export")
async def export_me(request: Request, auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    async with st.db.tx() as conn:
        user = await conn.fetchrow("SELECT id, email, name, email_verified_at, totp_enabled, created_at FROM users "
                                   "WHERE id = $1", auth.user_id)
        sessions = await conn.fetch("SELECT id, user_agent, ip::text, created_at, last_used_at, revoked_at "
                                    "FROM sessions WHERE user_id = $1", auth.user_id)
    async with st.db.tenant_tx(auth.org_id) as conn:
        convs = await conn.fetch("SELECT id, title, created_at, updated_at FROM conversations "
                                 "WHERE user_id = $1 ORDER BY created_at", auth.user_id)
        msgs = await conn.fetch("SELECT m.id, m.conversation_id, m.role, m.content, m.feedback, m.feedback_note, "
                                "m.created_at FROM messages m JOIN conversations c ON c.id = m.conversation_id "
                                "WHERE c.user_id = $1 AND NOT m.superseded ORDER BY m.created_at", auth.user_id)
        watches = await conn.fetch("SELECT provision_id, created_at FROM provision_watches WHERE user_id = $1",
                                   auth.user_id)
    by_conv: dict[str, list] = {}
    for m in msgs:
        by_conv.setdefault(str(m["conversation_id"]), []).append(dict(m))
    data = {
        "exported_at": datetime.now().astimezone().isoformat(), "user": dict(user),
        "sessions": [dict(s) for s in sessions],
        "conversations": [dict(c) | {"messages": by_conv.get(str(c["id"]), [])} for c in convs],
        "watches": [dict(w) for w in watches],
    }
    body = json.dumps(data, ensure_ascii=False, default=str, indent=1)
    return Response(body, media_type="application/json",
                    headers={"Content-Disposition":
                             f'attachment; filename="{tr("export.myDataFilename", request_locale(request))}.json"'})


@router.delete("/me", status_code=204)
async def delete_me(body: DeleteMe, request: Request, auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    async with st.db.tx() as conn:
        row = await conn.fetchrow("SELECT password_hash FROM users WHERE id = $1", auth.user_id)
        if row["password_hash"] and not passwords.verify_password(body.password, row["password_hash"]):
            raise ApiError(401, "invalid_credentials", "err.passwordWrong")
        sids = [str(r["id"]) for r in await conn.fetch("SELECT id FROM sessions WHERE user_id = $1", auth.user_id)]
        owned = await conn.fetch("SELECT o.id FROM orgs o JOIN memberships m ON m.org_id = o.id "
                                 "WHERE m.user_id = $1 AND m.role = 'owner' AND o.personal", auth.user_id)
        await audit(conn, "account_deleted", user_id=auth.user_id, org_id=auth.org_id, ip=client_ip(request),
                    orgs=[str(o["id"]) for o in owned])
        await conn.execute("UPDATE users SET default_org_id = NULL WHERE id = $1", auth.user_id)
        # Dữ liệu tenant xóa trong transaction hệ thống (RLS chỉ cho xóa trong đúng tổ chức).
    async with st.db.system_tx() as conn:
        for o in owned:
            await conn.execute("UPDATE users SET default_org_id = NULL WHERE default_org_id = $1", o["id"])
            await conn.execute("DELETE FROM orgs WHERE id = $1", o["id"])
        await conn.execute("DELETE FROM users WHERE id = $1", auth.user_id)
    await deny_sids(st.redis, sids, st.settings.ACCESS_TOKEN_TTL_SECONDS)
    await st.ephemeral.purge(f"u:{auth.user_id}")  # hội thoại tạm (chưa xác minh email)
    for o in owned:
        st.rag.invalidate(o["id"])
    resp = Response(status_code=204)
    resp.delete_cookie("lq_refresh", path="/api/v1/auth")
    return resp
