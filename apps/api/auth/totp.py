"""TOTP 2FA (pyotp), chống dùng lại cùng một mã trong cửa sổ hiệu lực."""
from __future__ import annotations

import pyotp

ISSUER = "Hỏi Luật"


def new_secret() -> str:
    return pyotp.random_base32()


def provisioning_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=ISSUER)


def verify_code(secret: str | None, code: str | None) -> bool:
    if not secret or not code:
        return False
    code = code.strip().replace(" ", "")
    if not code.isdigit() or len(code) != 6:
        return False
    return pyotp.TOTP(secret).verify(code, valid_window=1)


async def verify_once(redis, user_id: str, secret: str | None, code: str | None) -> bool:
    """Như verify_code nhưng mỗi mã chỉ dùng được một lần (lưu trong Redis 90 giây)."""
    if not verify_code(secret, code):
        return False
    key = f"totp_used:{user_id}:{code.strip()}"
    return bool(await redis.set(key, "1", nx=True, ex=90))
