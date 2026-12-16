"""Phiên đăng nhập và refresh token.

Refresh token là chuỗi ngẫu nhiên (không phải JWT), chỉ lưu SHA-256, xoay vòng mỗi lần dùng.
Token đã dùng bị đem dùng lại -> coi như bị đánh cắp: thu hồi cả phiên.
Thu hồi phiên còn ghi sid vào danh sách chặn trong Redis tới khi access token cuối cùng hết hạn,
nên access token bị từ chối ngay lập tức.
"""
from __future__ import annotations

import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import timedelta

log = logging.getLogger(__name__)

DENY_PREFIX = "deny:sid:"


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


@dataclass
class RefreshResult:
    ok: bool
    session_id: str | None = None
    user_id: str | None = None
    org_id: str | None = None
    token: str | None = None
    reason: str = ""


async def _new_refresh(conn, session_id, ttl_days: int) -> str:
    token = secrets.token_urlsafe(48)
    await conn.execute("INSERT INTO refresh_tokens (session_id, token_hash, expires_at) "
                       "VALUES ($1, $2, now() + $3::interval)", session_id, hash_token(token), timedelta(days=ttl_days))
    return token


async def create_session(conn, *, user_id, org_id, user_agent: str, ip: str | None, ttl_days: int) -> tuple[str, str]:
    sid = await conn.fetchval(
        "INSERT INTO sessions (user_id, org_id, user_agent, ip, expires_at) "
        "VALUES ($1, $2, $3, $4::inet, now() + $5::interval) RETURNING id",
        user_id, org_id, (user_agent or "")[:300], ip, timedelta(days=ttl_days))
    return str(sid), await _new_refresh(conn, sid, ttl_days)


async def rotate(conn, redis, token: str, *, ttl_days: int, access_ttl: int, grace_seconds: int = 30) -> RefreshResult:
    """Xoay refresh token. Token vừa được xoay trong `grace_seconds` (nhiều tab refresh cùng lúc) -> cấp token kế
    tiếp mới trong cùng phiên thay vì thu hồi; dùng lại sau cửa sổ đó -> thu hồi cả phiên."""
    if not token or len(token) > 200:
        return RefreshResult(False, reason="missing")
    row = await conn.fetchrow(
        "SELECT r.id, r.session_id, r.used_at, r.expires_at < now() AS expired, s.user_id, s.org_id, "
        "r.used_at > now() - make_interval(secs => $2) AS in_grace, "
        "s.revoked_at, s.expires_at < now() AS session_expired "
        "FROM refresh_tokens r JOIN sessions s ON s.id = r.session_id WHERE r.token_hash = $1 FOR UPDATE OF r, s",
        hash_token(token), float(grace_seconds))
    if row is None:
        return RefreshResult(False, reason="unknown")
    sid = str(row["session_id"])
    if row["revoked_at"] is not None or row["session_expired"]:
        return RefreshResult(False, sid, reason="session_revoked")
    if row["used_at"] is not None and row["in_grace"] and not row["expired"]:
        # Đua giữa các tab: token vừa xoay vài giây trước -> cấp thêm một token kế tiếp, không thu hồi.
        await conn.execute("UPDATE sessions SET last_used_at = now() WHERE id = $1", row["session_id"])
        new = await _new_refresh(conn, row["session_id"], ttl_days)
        return RefreshResult(True, sid, str(row["user_id"]), str(row["org_id"]), new, reason="grace")
    if row["used_at"] is not None:
        log.warning("refresh token bị dùng lại, thu hồi phiên %s", sid)
        await revoke_sessions(conn, redis, [sid], reason="refresh_reuse", access_ttl=access_ttl)
        return RefreshResult(False, sid, reason="reuse")
    if row["expired"]:
        return RefreshResult(False, sid, reason="expired")
    await conn.execute("UPDATE refresh_tokens SET used_at = now() WHERE id = $1", row["id"])
    await conn.execute("UPDATE sessions SET last_used_at = now() WHERE id = $1", row["session_id"])
    new = await _new_refresh(conn, row["session_id"], ttl_days)
    return RefreshResult(True, sid, str(row["user_id"]), str(row["org_id"]), new)


async def deny_sids(redis, sids: list[str], access_ttl: int) -> None:
    if not sids:
        return
    pipe = redis.pipeline()
    for sid in sids:
        pipe.set(DENY_PREFIX + str(sid), "1", ex=access_ttl + 60)
    await pipe.execute()


async def is_denied(redis, sid: str) -> bool:
    return bool(await redis.exists(DENY_PREFIX + str(sid)))


async def revoke_sessions(conn, redis, sids: list[str], *, reason: str, access_ttl: int) -> None:
    if not sids:
        return
    await conn.execute("UPDATE sessions SET revoked_at = now(), revoke_reason = $2 "
                       "WHERE id = ANY($1::uuid[]) AND revoked_at IS NULL", [str(s) for s in sids], reason)
    await deny_sids(redis, [str(s) for s in sids], access_ttl)


async def revoke_user_sessions(conn, redis, user_id, *, reason: str, access_ttl: int,
                               except_sid: str | None = None) -> list[str]:
    rows = await conn.fetch("SELECT id FROM sessions WHERE user_id = $1 AND revoked_at IS NULL", user_id)
    sids = [str(r["id"]) for r in rows if str(r["id"]) != (except_sid or "")]
    await revoke_sessions(conn, redis, sids, reason=reason, access_ttl=access_ttl)
    return sids
