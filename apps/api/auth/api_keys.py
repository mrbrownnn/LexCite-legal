"""API key `lq_live_<random>`: hiện một lần, chỉ lưu SHA-256."""
from __future__ import annotations

import hashlib
import secrets

PREFIX = "lq_live_"


def generate() -> tuple[str, str, bytes]:
    """-> (key đầy đủ, prefix hiển thị, hash)."""
    key = PREFIX + secrets.token_urlsafe(32)
    return key, key[: len(PREFIX) + 6], hash_key(key)


def hash_key(key: str) -> bytes:
    return hashlib.sha256(key.encode()).digest()


def looks_like_key(token: str) -> bool:
    return token.startswith(PREFIX) and len(token) > len(PREFIX) + 20
