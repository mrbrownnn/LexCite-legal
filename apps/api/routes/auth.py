"""Đăng ký, đăng nhập, refresh xoay vòng, đăng xuất, xác minh email, quên mật khẩu, Google OIDC, 2FA."""
from __future__ import annotations

import logging
import secrets
import time
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, EmailStr, Field

from apps.api.audit import audit
from apps.api.auth import email_tokens, oauth, passwords, totp
from apps.api.auth.sessions import create_session, hash_token, revoke_sessions, revoke_user_sessions, rotate
from apps.api.billing import entitlements
from apps.api.deps import AuthContext, client_ip, get_auth
from apps.api.ephemeral import claim_guest, migrate_to_db
from apps.api.errors import ApiError, not_found
from apps.api.i18n import DEFAULT_LOCALE, normalize_locale, request_locale, tr

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE = "lq_refresh"
COOKIE_PATH = "/api/v1/auth"
FAIL_WINDOW = 15 * 60
MAX_FAILS_ACCOUNT = 5
MAX_FAILS_IP = 20


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)
    name: str = Field(default="", max_length=120)
    locale: Literal["vi", "en"] | None = None   # mặc định: theo Accept-Language
    challenge: str | None = Field(default=None, max_length=300)   # từ GET /auth/challenge
    website: str = Field(default="", max_length=200)              # trường bẫy: người thật để trống
    guest_token: str | None = Field(default=None, max_length=300)  # giữ hội thoại dùng thử


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)
    totp_code: str | None = Field(default=None, max_length=12)
    guest_token: str | None = Field(default=None, max_length=300)


class TokenIn(BaseModel):
    token: str = Field(max_length=300)


class EmailIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(max_length=300)
    new_password: str = Field(max_length=256)


class CodeIn(BaseModel):
    code: str = Field(max_length=12)


# ---------------------------------------------------------------------- helpers
USER_COLS = ("id, email, name, email_verified_at, totp_enabled, is_admin, default_org_id, password_hash, totp_secret, "
             "locale")


def user_public(row) -> dict:
    return {"id": str(row["id"]), "email": row["email"], "name": row["name"],
            "email_verified": row["email_verified_at"] is not None, "totp_enabled": row["totp_enabled"],
            "is_admin": row["is_admin"], "locale": row["locale"]}


async def roles_for(conn, user_row, org_id) -> list[str]:
    role = await conn.fetchval("SELECT role FROM memberships WHERE org_id = $1 AND user_id = $2", org_id,
                               user_row["id"])
    roles = [role] if role else []
    if user_row["is_admin"]:
        roles.append("admin")
    return roles


async def auth_response(request: Request, conn, user_row, org_id, sid: str, refresh: str | None,
                        status: int = 200) -> JSONResponse:
    st = request.app.state
    plan = await entitlements.service().plan_of(org_id)
    token = st.jwt.issue(user_id=str(user_row["id"]), org_id=str(org_id), plan=plan,
                         roles=await roles_for(conn, user_row, org_id), sid=sid,
                         locale=user_row["locale"])
    resp = JSONResponse({"access_token": token, "token_type": "Bearer", "expires_in": st.settings.ACCESS_TOKEN_TTL_SECONDS,
                         "user": user_public(user_row)}, status_code=status)
    if refresh:
        set_refresh_cookie(request, resp, refresh)
    resp.headers["Cache-Control"] = "no-store"
    return resp


def set_refresh_cookie(request: Request, resp: Response, refresh: str) -> None:
    s = request.app.state.settings
    resp.set_cookie(COOKIE, refresh, max_age=s.REFRESH_TOKEN_TTL_DAYS * 86400, httponly=True,
                    secure=s.COOKIE_SECURE, samesite="lax", path=COOKIE_PATH)


def clear_refresh_cookie(request: Request, resp: Response) -> None:
    s = request.app.state.settings
    resp.delete_cookie(COOKIE, path=COOKIE_PATH, httponly=True, secure=s.COOKIE_SECURE, samesite="lax")


async def start_session(request: Request, conn, user_row, org_id) -> tuple[str, str]:
    s = request.app.state.settings
    return await create_session(conn, user_id=user_row["id"], org_id=org_id,
                                user_agent=request.headers.get("user-agent", ""), ip=client_ip(request),
                                ttl_days=s.REFRESH_TOKEN_TTL_DAYS)


async def create_user(conn, *, email: str, name: str, password_hash: str | None, google_sub: str | None = None,
                      verified: bool = False, locale: str = DEFAULT_LOCALE):
    org_id = await conn.fetchval("INSERT INTO orgs (name, personal) VALUES ($1, true) RETURNING id",
                                 name or email.split("@")[0])
    row = await conn.fetchrow(
        f"INSERT INTO users (email, name, password_hash, google_sub, default_org_id, email_verified_at, locale) "
        f"VALUES ($1, $2, $3, $4, $5, CASE WHEN $6 THEN now() END, $7) RETURNING {USER_COLS}",
        email, name, password_hash, google_sub, org_id, verified, locale)
    await conn.execute("INSERT INTO memberships (org_id, user_id, role) VALUES ($1, $2, 'owner')", org_id, row["id"])
    await conn.execute("INSERT INTO subscriptions (org_id, plan_id, status, provider) VALUES ($1, 'free', 'active', 'none')",
                       org_id)
    return row


async def send_verification(request: Request, conn, user_row) -> None:
    st = request.app.state
    token = await email_tokens.create(conn, user_row["id"], "verify_email")
    link = f"{st.settings.WEB_URL}/verify-email?token={token}"
    loc = user_row["locale"]
    await st.email.send(user_row["email"], tr("email.verify.subject", loc),
                        tr("email.verify.body", loc, name=user_row["name"] or tr("email.friend", loc), link=link))


async def _check_login_limit(redis, email: str, ip: str | None) -> None:
    keys = [f"loginfail:acct:{email.lower()}"] + ([f"loginfail:ip:{ip}"] if ip else [])
    vals = await redis.mget(keys)
    limits = [MAX_FAILS_ACCOUNT, MAX_FAILS_IP]
    for k, v, lim in zip(keys, vals, limits):
        if v is not None and int(v) >= lim:
            ttl = max(1, await redis.ttl(k))
            raise ApiError(429, "rate_limited",
                           "err.loginLocked", params={"minutes": max(1, ttl // 60)},
                           headers={"Retry-After": str(ttl)}, retry_after=ttl)


async def _login_failed(redis, email: str, ip: str | None) -> None:
    pipe = redis.pipeline()
    for k in [f"loginfail:acct:{email.lower()}"] + ([f"loginfail:ip:{ip}"] if ip else []):
        pipe.incr(k)
        pipe.expire(k, FAIL_WINDOW, nx=True)
    await pipe.execute()


# ---------------------------------------------------------------------- chống bot khi đăng ký
CHALLENGE_FAILED = "Không xác minh được yêu cầu đăng ký. Vui lòng tải lại trang rồi thử lại."


@router.get("/challenge")
async def challenge(request: Request):
    """Thử thách ký HMAC (không lưu DB): gửi kèm khi đăng ký; dùng một lần, có tuổi tối thiểu/tối đa."""
    st = request.app.state
    token = st.signer.sign("register", f"c1:{secrets.token_urlsafe(12)}:{int(time.time() * 1000)}")
    return JSONResponse({"challenge": token, "min_seconds": st.settings.REGISTER_CHALLENGE_MIN_SECONDS},
                        headers={"Cache-Control": "no-store"})


async def _check_challenge(request: Request, body: RegisterIn) -> None:
    st, s = request.app.state, request.app.state.settings
    if body.website.strip():
        log.info("đăng ký bị chặn: trường bẫy có dữ liệu")
        raise ApiError(400, "challenge_failed", CHALLENGE_FAILED)
    if not s.REGISTER_CHALLENGE_REQUIRED:
        return
    payload = st.signer.verify("register", body.challenge or "")
    try:
        prefix, nonce, issued_ms = (payload or "").split(":")
        age = time.time() - int(issued_ms) / 1000
    except ValueError:
        raise ApiError(400, "challenge_failed", CHALLENGE_FAILED) from None
    if prefix != "c1" or age < s.REGISTER_CHALLENGE_MIN_SECONDS or age > s.REGISTER_CHALLENGE_MAX_SECONDS:
        raise ApiError(400, "challenge_failed", CHALLENGE_FAILED)
    try:
        fresh = await st.redis.set(f"regchal:{nonce}", "1", nx=True, ex=s.REGISTER_CHALLENGE_MAX_SECONDS + 60)
    except Exception:  # noqa: BLE001 - Redis lỗi: chữ ký + tuổi vẫn còn hiệu lực
        fresh = True
    if not fresh:
        raise ApiError(400, "challenge_failed", CHALLENGE_FAILED)


async def _check_domain_limit(request: Request, email: str) -> None:
    st, s = request.app.state, request.app.state.settings
    domain = email.rpartition("@")[2]
    if domain in {d.lower() for d in s.REGISTER_DOMAIN_EXEMPT}:
        return
    await st.ratelimiter.enforce(request, [(f"regdomain:{domain}", s.ip_limit(s.RL_REGISTER_DOMAIN_PER_HOUR), 3600)],
                                 message="Có quá nhiều tài khoản đăng ký từ tên miền email này. "
                                         "Vui lòng thử lại sau {retry} giây.")


async def _claim_after_auth(request: Request, guest_token: str | None, user_row) -> None:
    """Đăng ký/đăng nhập kèm token khách: giữ lại hội thoại dùng thử (lỗi không làm hỏng đăng nhập)."""
    if not guest_token:
        return
    try:
        await claim_guest(request.app.state, guest_token, user_row["id"], user_row["default_org_id"])
    except ApiError as exc:
        log.info("không nhận được hội thoại dùng thử: %s", exc.error)
    except Exception:
        log.exception("lỗi khi nhận hội thoại dùng thử")


# ---------------------------------------------------------------------- routes
@router.post("/register", status_code=201)
async def register(body: RegisterIn, request: Request):
    st = request.app.state
    email = body.email.lower()
    await _check_challenge(request, body)
    await _check_domain_limit(request, email)
    passwords.check_strength(body.password, email)
    pw_hash = passwords.hash_password(body.password)
    async with st.db.tx() as conn:
        if await conn.fetchval("SELECT 1 FROM users WHERE email = $1", email):
            raise ApiError(409, "email_taken", "err.emailTaken")
        user = await create_user(conn, email=email, name=body.name.strip(), password_hash=pw_hash,
                                 locale=body.locale or request_locale(request))
        sid, refresh = await start_session(request, conn, user, user["default_org_id"])
        await audit(conn, "register", user_id=user["id"], org_id=user["default_org_id"], ip=client_ip(request))
        await send_verification(request, conn, user)
        resp = await auth_response(request, conn, user, user["default_org_id"], sid, refresh, status=201)
    await _claim_after_auth(request, body.guest_token, user)
    return resp


@router.post("/login")
async def login(body: LoginIn, request: Request):
    st = request.app.state
    email, ip = body.email.lower(), client_ip(request)
    await _check_login_limit(st.redis, email, ip)
    async with st.db.tx() as conn:
        user = await conn.fetchrow(f"SELECT {USER_COLS}, disabled_at FROM users WHERE email = $1", email)
        ok = passwords.verify_password(body.password, user["password_hash"] if user else None)
        if not user or not ok or user["disabled_at"] is not None:
            await _login_failed(st.redis, email, ip)
            raise ApiError(401, "invalid_credentials", "err.invalidCredentials")
        if user["totp_enabled"]:
            if not body.totp_code:
                raise ApiError(401, "totp_required", "err.totpRequired")
            if not await totp.verify_once(st.redis, str(user["id"]), user["totp_secret"], body.totp_code):
                await _login_failed(st.redis, email, ip)
                raise ApiError(401, "invalid_totp", "err.totpInvalidOrUsed")
        if passwords.needs_rehash(user["password_hash"]):
            await conn.execute("UPDATE users SET password_hash = $2 WHERE id = $1", user["id"],
                               passwords.hash_password(body.password))
        await st.redis.delete(f"loginfail:acct:{email}")
        org_id = user["default_org_id"]
        sid, refresh = await start_session(request, conn, user, org_id)
        resp = await auth_response(request, conn, user, org_id, sid, refresh)
    # Nhật ký đăng nhập: giá trị thấp, ghi trễ theo lô
    await st.writebehind.audit("login", user_id=user["id"], org_id=org_id, ip=ip, method="password")
    await _claim_after_auth(request, body.guest_token, user)
    return resp


@router.post("/refresh")
async def refresh(request: Request):
    st = request.app.state
    token = request.cookies.get(COOKIE, "")
    async with st.db.tx() as conn:
        res = await rotate(conn, st.redis, token, ttl_days=st.settings.REFRESH_TOKEN_TTL_DAYS,
                           access_ttl=st.settings.ACCESS_TOKEN_TTL_SECONDS,
                           grace_seconds=st.settings.REFRESH_REUSE_GRACE_SECONDS)
        if res.ok:
            user = await conn.fetchrow(f"SELECT {USER_COLS} FROM users WHERE id = $1 AND disabled_at IS NULL",
                                       res.user_id)
            if user is not None:
                return await auth_response(request, conn, user, res.org_id, res.session_id, res.token)
    # Lỗi phải trả sau khi transaction commit (thu hồi phiên khi token bị dùng lại vẫn được lưu).
    resp = JSONResponse({"error": "unauthorized", "message": tr("err.sessionExpired", request_locale(request))},
                        status_code=401)
    clear_refresh_cookie(request, resp)
    return resp


@router.post("/logout", status_code=204)
async def logout(request: Request):
    st = request.app.state
    sid = None
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        try:
            sid = st.jwt.verify(auth[7:].strip())["sid"]
        except Exception:  # noqa: BLE001
            sid = None
    async with st.db.tx() as conn:
        token = request.cookies.get(COOKIE)
        if token and not sid:
            sid = await conn.fetchval("SELECT session_id FROM refresh_tokens WHERE token_hash = $1", hash_token(token))
        if sid:
            await revoke_sessions(conn, st.redis, [str(sid)], reason="logout",
                                  access_ttl=st.settings.ACCESS_TOKEN_TTL_SECONDS)
    resp = Response(status_code=204)
    clear_refresh_cookie(request, resp)
    return resp


@router.post("/verify-email", status_code=204)
async def verify_email(body: TokenIn, request: Request):
    st = request.app.state
    async with st.db.tx() as conn:
        uid = await email_tokens.consume(conn, body.token, "verify_email")
        if uid is None:
            raise ApiError(400, "invalid_token", "err.verifyLinkInvalid")
        org_id = await conn.fetchval("UPDATE users SET email_verified_at = COALESCE(email_verified_at, now()) "
                                     "WHERE id = $1 RETURNING default_org_id", uid)
    # Hội thoại tạm (Redis) của tài khoản chưa xác minh -> Postgres. Lỗi ở đây không làm hỏng xác minh:
    # request chat kế tiếp sẽ chuyển lại (idempotent).
    try:
        await migrate_to_db(st, f"u:{uid}", uid, org_id)
    except Exception:
        log.exception("chưa chuyển được hội thoại tạm sau khi xác minh email")
    return Response(status_code=204)


@router.post("/resend-verification", status_code=204)
async def resend_verification(request: Request, auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    key = f"resend_verify:{auth.user_id}"
    if not await st.redis.set(key, "1", nx=True, ex=60):
        raise ApiError(429, "rate_limited", "err.resendWait", headers={"Retry-After": "60"},
                       retry_after=60)
    async with st.db.tx() as conn:
        user = await conn.fetchrow(f"SELECT {USER_COLS} FROM users WHERE id = $1", auth.user_id)
        if user and user["email_verified_at"] is None:
            await send_verification(request, conn, user)
    return Response(status_code=204)


@router.post("/forgot-password", status_code=202)
async def forgot_password(body: EmailIn, request: Request):
    st = request.app.state
    email = body.email.lower()
    # Giới hạn gửi để không bị dùng làm công cụ spam; luôn trả 202 để không lộ email có tồn tại hay không.
    if await st.redis.set(f"forgot:{email}", "1", nx=True, ex=60):
        async with st.db.tx() as conn:
            user = await conn.fetchrow(f"SELECT {USER_COLS} FROM users WHERE email = $1 AND disabled_at IS NULL", email)
            if user is not None:
                token = await email_tokens.create(conn, user["id"], "reset_password")
                link = f"{st.settings.WEB_URL}/reset-password?token={token}"
                loc = user["locale"]
                await st.email.send(email, tr("email.reset.subject", loc), tr("email.reset.body", loc, link=link))
    return JSONResponse({"ok": True}, status_code=202)


@router.post("/reset-password", status_code=204)
async def reset_password(body: ResetIn, request: Request):
    st = request.app.state
    async with st.db.tx() as conn:
        uid = await email_tokens.consume(conn, body.token, "reset_password")
        if uid is None:
            raise ApiError(400, "invalid_token", "err.resetLinkInvalid")
        email = await conn.fetchval("SELECT email FROM users WHERE id = $1", uid)
        passwords.check_strength(body.new_password, email)
        await conn.execute("UPDATE users SET password_hash = $2, email_verified_at = COALESCE(email_verified_at, now()) "
                           "WHERE id = $1", uid, passwords.hash_password(body.new_password))
        await revoke_user_sessions(conn, st.redis, uid, reason="password_reset",
                                   access_ttl=st.settings.ACCESS_TOKEN_TTL_SECONDS)
        await audit(conn, "password_change", user_id=uid, ip=client_ip(request), method="reset")
    await st.redis.delete(f"loginfail:acct:{email}")
    return Response(status_code=204)


# ---------------------------------------------------------------------- Google OIDC
@router.get("/google/start")
async def google_start(request: Request, next: str = "/chat"):
    st = request.app.state
    if not st.settings.google_enabled:
        raise not_found("err.googleNotConfigured")
    url = await oauth.start(st.redis, st.settings, oauth.safe_next(next))
    return RedirectResponse(url, status_code=302)


@router.get("/google/callback")
async def google_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    st = request.app.state
    s = st.settings
    if not s.google_enabled:
        raise not_found("err.googleNotConfigured")
    fail = RedirectResponse(f"{s.WEB_URL}/login?error=google", status_code=302)
    if error or not code or not state:
        return fail
    try:
        info, next_path = await oauth.finish(st.redis, s, code, state)
    except oauth.OAuthError:
        return fail
    async with st.db.tx() as conn:
        user = await conn.fetchrow(f"SELECT {USER_COLS}, disabled_at FROM users WHERE google_sub = $1", info["sub"])
        if user is None:
            user = await conn.fetchrow(f"SELECT {USER_COLS}, disabled_at FROM users WHERE email = $1",
                                       info["email"].lower())
            if user is not None:
                # Liên kết với tài khoản có sẵn: Google đã xác minh email này.
                await conn.execute("UPDATE users SET google_sub = $2, email_verified_at = COALESCE(email_verified_at, "
                                   "now()) WHERE id = $1", user["id"], info["sub"])
            else:
                user = await create_user(conn, email=info["email"].lower(), name=info.get("name", "")[:120],
                                         password_hash=None, google_sub=info["sub"], verified=True,
                                         locale=normalize_locale(request.cookies.get("lq_locale")) or DEFAULT_LOCALE)
        elif user["disabled_at"] is not None:
            return fail
        org_id = user["default_org_id"]
        _, refresh_token = await start_session(request, conn, user, org_id)
    await st.writebehind.audit("login", user_id=user["id"], org_id=org_id, ip=client_ip(request), method="google")
    resp = RedirectResponse(f"{s.WEB_URL}/auth/callback?next={quote(next_path)}", status_code=302)
    set_refresh_cookie(request, resp, refresh_token)
    return resp


# ---------------------------------------------------------------------- 2FA
@router.post("/2fa/setup")
async def totp_setup(request: Request, auth: AuthContext = Depends(get_auth)):
    async with request.app.state.db.tx() as conn:
        user = await conn.fetchrow("SELECT email, totp_enabled FROM users WHERE id = $1", auth.user_id)
        if user["totp_enabled"]:
            raise ApiError(409, "totp_already_enabled", "err.totpAlreadyEnabled")
        secret = totp.new_secret()
        await conn.execute("UPDATE users SET totp_secret = $2 WHERE id = $1", auth.user_id, secret)
    return {"secret": secret, "otpauth_url": totp.provisioning_uri(secret, user["email"])}


@router.post("/2fa/enable", status_code=204)
async def totp_enable(body: CodeIn, request: Request, auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    async with st.db.tx() as conn:
        secret = await conn.fetchval("SELECT totp_secret FROM users WHERE id = $1", auth.user_id)
        if not await totp.verify_once(st.redis, auth.user_id, secret, body.code):
            raise ApiError(400, "invalid_totp", "err.totpInvalid")
        await conn.execute("UPDATE users SET totp_enabled = true WHERE id = $1", auth.user_id)
        await audit(conn, "totp_enabled", user_id=auth.user_id, org_id=auth.org_id, ip=client_ip(request))
    return Response(status_code=204)


@router.post("/2fa/disable", status_code=204)
async def totp_disable(body: CodeIn, request: Request, auth: AuthContext = Depends(get_auth)):
    st = request.app.state
    async with st.db.tx() as conn:
        row = await conn.fetchrow("SELECT totp_secret, totp_enabled FROM users WHERE id = $1", auth.user_id)
        if not row["totp_enabled"]:
            return Response(status_code=204)
        if not await totp.verify_once(st.redis, auth.user_id, row["totp_secret"], body.code):
            raise ApiError(400, "invalid_totp", "err.totpInvalid")
        await conn.execute("UPDATE users SET totp_enabled = false, totp_secret = NULL WHERE id = $1", auth.user_id)
        await audit(conn, "totp_disabled", user_id=auth.user_id, org_id=auth.org_id, ip=client_ip(request))
    return Response(status_code=204)

