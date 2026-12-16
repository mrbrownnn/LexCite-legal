"""Đăng nhập Google: OpenID Connect + PKCE. state/nonce/code_verifier lưu trong Redis (10 phút, dùng một lần).
id_token được xác minh bằng JWKS của Google (PyJWKClient): chữ ký RS256, aud, iss, exp, nonce."""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
from urllib.parse import urlencode

import httpx
import jwt

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
STATE_TTL = 600

_jwks_client: jwt.PyJWKClient | None = None


class OAuthError(Exception):
    pass


def safe_next(path: str | None) -> str:
    """Chỉ cho phép đường dẫn nội bộ (chống open redirect)."""
    if not path or not path.startswith("/") or path.startswith("//") or "\\" in path or len(path) > 300:
        return "/chat"
    return path


def redirect_uri(settings) -> str:
    return f"{settings.API_URL.rstrip('/')}/api/v1/auth/google/callback"


async def start(redis, settings, next_path: str) -> str:
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    await redis.set(f"oauth:{state}", json.dumps({"verifier": verifier, "nonce": nonce, "next": next_path}),
                    ex=STATE_TTL)
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID, "redirect_uri": redirect_uri(settings), "response_type": "code",
        "scope": "openid email profile", "state": state, "nonce": nonce, "code_challenge": challenge,
        "code_challenge_method": "S256", "prompt": "select_account",
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def verify_id_token(id_token: str, client_id: str, nonce: str) -> dict:
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = jwt.PyJWKClient(JWKS_URL, cache_keys=True)
    try:
        key = _jwks_client.get_signing_key_from_jwt(id_token)
        claims = jwt.decode(id_token, key.key, algorithms=["RS256"], audience=client_id,
                            options={"require": ["iss", "aud", "exp", "iat", "sub"]})
    except jwt.PyJWTError as exc:
        raise OAuthError(f"id_token không hợp lệ: {exc}") from exc
    if claims.get("iss") not in ISSUERS:
        raise OAuthError("iss sai")
    if not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
        raise OAuthError("nonce sai")
    if not claims.get("email") or not claims.get("email_verified"):
        raise OAuthError("email chưa được Google xác minh")
    return claims


async def finish(redis, settings, code: str, state: str) -> tuple[dict, str]:
    raw = await redis.getdel(f"oauth:{state}")
    if not raw:
        raise OAuthError("state không hợp lệ hoặc đã hết hạn")
    saved = json.loads(raw)
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(TOKEN_URL, data={
            "code": code, "client_id": settings.GOOGLE_CLIENT_ID, "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": redirect_uri(settings), "grant_type": "authorization_code",
            "code_verifier": saved["verifier"],
        })
    if r.status_code != 200 or "id_token" not in r.json():
        raise OAuthError("đổi mã thất bại")
    claims = verify_id_token(r.json()["id_token"], settings.GOOGLE_CLIENT_ID, saved["nonce"])
    return claims, safe_next(saved.get("next"))
