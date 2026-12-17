"""Dependency dùng chung: người dùng/tổ chức hiện tại (JWT hoặc API key), vai trò, quyền lợi theo gói."""
from __future__ import annotations

from dataclasses import dataclass, field

from fastapi import Depends, Request

from apps.api.auth import api_keys as ak
from apps.api.auth.jwt import TokenError
from apps.api.auth.sessions import is_denied
from apps.api.billing import entitlements
from apps.api.errors import ApiError, forbidden, plan_required, unauthorized
from apps.api.logging_setup import bind_org
from apps.api.net import request_client_ip


@dataclass
class AuthContext:
    user_id: str | None
    org_id: str
    roles: list[str] = field(default_factory=list)
    sid: str | None = None
    plan: str = "free"
    api_key_id: str | None = None
    scopes: list[str] = field(default_factory=list)
    key_rate_limit: int | None = None
    locale: str | None = None

    @property
    def is_api_key(self) -> bool:
        return self.api_key_id is not None


def _bearer(request: Request) -> str | None:
    h = request.headers.get("authorization") or ""
    scheme, _, token = h.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


def client_ip(request: Request) -> str | None:
    # Chỉ tin X-Forwarded-For từ TRUSTED_PROXIES (apps/api/net.py).
    return request_client_ip(request)


async def _from_jwt(request: Request, token: str) -> AuthContext:
    st = request.app.state
    try:
        claims = st.jwt.verify(token)
    except TokenError as exc:
        raise unauthorized() from exc
    if await is_denied(st.redis, claims["sid"]):
        raise unauthorized("err.sessionRevoked")
    return AuthContext(user_id=claims["sub"], org_id=claims["org_id"], roles=list(claims.get("roles") or []),
                       sid=claims["sid"], plan=claims.get("plan", "free"), locale=claims.get("locale"))


async def _from_api_key(request: Request, token: str) -> AuthContext:
    db = request.app.state.db
    # Tra theo hash trước khi biết tổ chức: transaction hệ thống, chỉ một truy vấn đọc theo khóa duy nhất.
    async with db.system_tx() as conn:
        row = await conn.fetchrow(
            "SELECT id, org_id, created_by, scopes, rate_limit_per_min FROM api_keys "
            "WHERE key_hash = $1 AND revoked_at IS NULL", ak.hash_key(token))
    if row is None:
        raise unauthorized("err.apiKeyInvalid")
    # last_used_at: ghi trễ theo lô (write-behind), không UPDATE mỗi request
    await request.app.state.writebehind.api_key_used(row["id"])
    return AuthContext(user_id=str(row["created_by"]) if row["created_by"] else None, org_id=str(row["org_id"]),
                       roles=["api_key"], api_key_id=str(row["id"]), scopes=list(row["scopes"]),
                       key_rate_limit=row["rate_limit_per_min"])


async def get_auth(request: Request) -> AuthContext:
    """Người dùng đăng nhập bằng access token (JWT). API key không dùng được cho các endpoint này."""
    token = _bearer(request)
    if not token:
        raise unauthorized("err.loginRequired")
    if ak.looks_like_key(token):
        raise forbidden("err.apiKeyPublicOnly")
    ctx = await _from_jwt(request, token)
    request.state.auth = ctx
    bind_org(ctx.org_id)
    return ctx


async def get_principal(request: Request) -> AuthContext:
    """JWT hoặc API key (API công khai)."""
    token = _bearer(request)
    if not token:
        raise unauthorized("err.apiKeyMissing")
    ctx = await (_from_api_key(request, token) if ak.looks_like_key(token) else _from_jwt(request, token))
    request.state.auth = ctx
    bind_org(ctx.org_id)
    return ctx


async def get_optional_auth(request: Request) -> AuthContext | None:
    if not _bearer(request):
        return None
    return await get_auth(request)


def require_role(*roles: str):
    async def dep(auth: AuthContext = Depends(get_auth)) -> AuthContext:
        if not set(roles) & set(auth.roles):
            raise forbidden()
        return auth
    return dep


def require_feature(feature: str, msg: str | None = None):
    async def dep(auth: AuthContext = Depends(get_auth)) -> AuthContext:
        if not await entitlements.can(auth.org_id, feature):
            raise plan_required(feature, msg)
        return auth
    return dep


async def require_admin(request: Request, auth: AuthContext = Depends(get_auth)) -> AuthContext:
    st = request.app.state
    async with st.db.tx() as conn:
        row = await conn.fetchrow("SELECT is_admin, totp_enabled FROM users WHERE id = $1 AND disabled_at IS NULL",
                                  auth.user_id)
    if row is None or not row["is_admin"]:
        raise forbidden("err.adminOnly")
    if st.settings.ADMIN_REQUIRE_2FA and not row["totp_enabled"]:
        raise ApiError(403, "forbidden", "err.admin2faRequired", reason="2fa_required")
    return auth
