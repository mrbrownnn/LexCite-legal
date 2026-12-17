"""Thành viên tổ chức và lời mời (gói Business)."""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, EmailStr

from apps.api.audit import audit
from apps.api.billing import entitlements
from apps.api.deps import AuthContext, client_ip, get_auth, require_role
from apps.api.errors import ApiError, forbidden, not_found, plan_required
from apps.api.i18n import request_locale, tr

router = APIRouter(prefix="/org", tags=["org"])
org_admin = require_role("owner", "admin")


class InviteIn(BaseModel):
    email: EmailStr
    role: Literal["admin", "member"] = "member"


class AcceptIn(BaseModel):
    token: str


class RoleIn(BaseModel):
    role: Literal["admin", "member"]


def _h(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


@router.get("/members")
async def members(request: Request, auth: AuthContext = Depends(get_auth)):
    async with request.app.state.db.tx() as conn:
        rows = await conn.fetch("SELECT u.id, u.email, u.name, m.role FROM memberships m JOIN users u ON u.id = m.user_id "
                                "WHERE m.org_id = $1 ORDER BY m.created_at", auth.org_id)
    return [{"user_id": str(r["id"]), "email": r["email"], "name": r["name"], "role": r["role"]} for r in rows]


@router.post("/invites", status_code=201)
async def invite(body: InviteIn, request: Request, auth: AuthContext = Depends(org_admin)):
    st = request.app.state
    max_members = await entitlements.limit(auth.org_id, "members")
    async with st.db.tx() as conn:
        n = await conn.fetchval("SELECT (SELECT count(*) FROM memberships WHERE org_id = $1) + "
                                "(SELECT count(*) FROM org_invites WHERE org_id = $1 AND accepted_at IS NULL "
                                "AND expires_at > now())", auth.org_id)
        if max_members is not None and n >= max_members:
            raise plan_required("members", "err.planMembers")
        token = secrets.token_urlsafe(32)
        await conn.execute("INSERT INTO org_invites (org_id, email, role, token_hash, invited_by, expires_at) "
                           "VALUES ($1, $2, $3, $4, $5, now() + $6::interval)", auth.org_id, body.email.lower(),
                           body.role, _h(token), auth.user_id, timedelta(days=7))
        org_name = await conn.fetchval("SELECT name FROM orgs WHERE id = $1", auth.org_id)
        # Người được mời đã có tài khoản -> ngôn ngữ của họ; chưa có -> ngôn ngữ người mời đang dùng.
        loc = await conn.fetchval("SELECT locale FROM users WHERE email = $1", body.email.lower()) \
            or request_locale(request)
        await audit(conn, "org_invite", user_id=auth.user_id, org_id=auth.org_id, ip=client_ip(request), role=body.role)
    url = f"{st.settings.WEB_URL}/invite?token={token}"
    await st.email.send(body.email, tr("email.invite.subject", loc, org=org_name),
                        tr("email.invite.body", loc, org=org_name, link=url))
    return {"invite_url": url}


@router.post("/invites/accept", status_code=204)
async def accept(body: AcceptIn, request: Request, auth: AuthContext = Depends(get_auth)):
    async with request.app.state.db.tx() as conn:
        inv = await conn.fetchrow("SELECT id, org_id, email, role FROM org_invites WHERE token_hash = $1 "
                                  "AND accepted_at IS NULL AND expires_at > now() FOR UPDATE", _h(body.token))
        if inv is None:
            raise ApiError(400, "invalid_token", "err.inviteInvalid")
        email = await conn.fetchval("SELECT email FROM users WHERE id = $1", auth.user_id)
        if email.lower() != inv["email"].lower():
            raise forbidden("err.inviteOtherEmail")
        await conn.execute("INSERT INTO memberships (org_id, user_id, role) VALUES ($1, $2, $3) ON CONFLICT DO NOTHING",
                           inv["org_id"], auth.user_id, inv["role"])
        await conn.execute("UPDATE org_invites SET accepted_at = now() WHERE id = $1", inv["id"])
        # Chuyển sang tổ chức mới: lần refresh tiếp theo cấp token cho tổ chức này.
        await conn.execute("UPDATE users SET default_org_id = $2 WHERE id = $1", auth.user_id, inv["org_id"])
        await conn.execute("UPDATE sessions SET org_id = $2 WHERE id = $1", auth.sid, inv["org_id"])
        await audit(conn, "org_join", user_id=auth.user_id, org_id=inv["org_id"], ip=client_ip(request))
    return Response(status_code=204)


@router.patch("/members/{user_id}")
async def set_role(user_id: UUID, body: RoleIn, request: Request, auth: AuthContext = Depends(org_admin)):
    async with request.app.state.db.tx() as conn:
        cur = await conn.fetchval("SELECT role FROM memberships WHERE org_id = $1 AND user_id = $2", auth.org_id, user_id)
        if cur is None:
            raise not_found("err.memberNotFound")
        if cur == "owner":
            raise forbidden("err.ownerRoleLocked")
        await conn.execute("UPDATE memberships SET role = $3 WHERE org_id = $1 AND user_id = $2", auth.org_id, user_id,
                           body.role)
        await audit(conn, "member_role", user_id=auth.user_id, org_id=auth.org_id, target=str(user_id), role=body.role)
    return {"user_id": str(user_id), "role": body.role}


@router.delete("/members/{user_id}", status_code=204)
async def remove_member(user_id: UUID, request: Request, auth: AuthContext = Depends(org_admin)):
    st = request.app.state
    async with st.db.tx() as conn:
        cur = await conn.fetchval("SELECT role FROM memberships WHERE org_id = $1 AND user_id = $2", auth.org_id, user_id)
        if cur is None:
            raise not_found("err.memberNotFound")
        if cur == "owner":
            raise forbidden("err.ownerNotRemovable")
        await conn.execute("DELETE FROM memberships WHERE org_id = $1 AND user_id = $2", auth.org_id, user_id)
        # Phiên của thành viên trong tổ chức này bị thu hồi ngay.
        sids = [str(r["id"]) for r in await conn.fetch(
            "SELECT id FROM sessions WHERE user_id = $1 AND org_id = $2 AND revoked_at IS NULL", user_id, auth.org_id)]
        from apps.api.auth.sessions import revoke_sessions

        await revoke_sessions(conn, st.redis, sids, reason="removed_from_org",
                              access_ttl=st.settings.ACCESS_TOKEN_TTL_SECONDS)
        personal = await conn.fetchval("SELECT o.id FROM orgs o JOIN memberships m ON m.org_id = o.id "
                                       "WHERE m.user_id = $1 AND o.personal LIMIT 1", user_id)
        await conn.execute("UPDATE users SET default_org_id = $2 WHERE id = $1 AND default_org_id = $3", user_id,
                           personal, auth.org_id)
        await audit(conn, "member_removed", user_id=auth.user_id, org_id=auth.org_id, target=str(user_id))
    return Response(status_code=204)
