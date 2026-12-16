"""Link một lần (xác minh email, đặt lại mật khẩu): token ngẫu nhiên, chỉ lưu SHA-256."""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

TTL = {"verify_email": timedelta(hours=48), "reset_password": timedelta(hours=1)}


def sha256(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


async def create(conn, user_id, purpose: str) -> str:
    token = secrets.token_urlsafe(32)
    # Link cũ cùng mục đích bị vô hiệu: chỉ link mới nhất dùng được.
    await conn.execute("UPDATE email_tokens SET used_at = now() WHERE user_id = $1 AND purpose = $2 AND used_at IS NULL",
                       user_id, purpose)
    await conn.execute("INSERT INTO email_tokens (user_id, purpose, token_hash, expires_at) "
                       "VALUES ($1, $2, $3, now() + $4::interval)", user_id, purpose, sha256(token), TTL[purpose])
    return token


async def consume(conn, token: str, purpose: str):
    """Đánh dấu đã dùng và trả về user_id, hoặc None nếu sai / hết hạn / đã dùng."""
    if not token or len(token) > 200:
        return None
    return await conn.fetchval(
        "UPDATE email_tokens SET used_at = now() WHERE token_hash = $1 AND purpose = $2 AND used_at IS NULL "
        "AND expires_at > now() RETURNING user_id", sha256(token), purpose)
