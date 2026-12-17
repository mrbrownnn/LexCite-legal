"""Mật khẩu: argon2id (argon2-cffi)."""
from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from apps.api.errors import ApiError

_ph = PasswordHasher()  # mặc định là argon2id
# Hash giả để so sánh khi email không tồn tại (giảm khác biệt thời gian phản hồi).
_DUMMY = _ph.hash("không-phải-mật-khẩu-thật")

MIN_LEN = 8
MAX_LEN = 256


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(pw: str, hashed: str | None) -> bool:
    try:
        return _ph.verify(hashed or _DUMMY, pw) and hashed is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(hashed: str) -> bool:
    return _ph.check_needs_rehash(hashed)


def check_strength(pw: str, email: str = "") -> None:
    if len(pw) < MIN_LEN:
        raise ApiError(422, "weak_password", "err.passwordTooShort", params={"min": MIN_LEN})
    if len(pw) > MAX_LEN:
        raise ApiError(422, "weak_password", "err.passwordTooLong")
    if email and pw.lower() == email.lower():
        raise ApiError(422, "weak_password", "err.passwordSameAsEmail")
    if len(set(pw)) < 4:
        raise ApiError(422, "weak_password", "err.passwordTooSimple")
