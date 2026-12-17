"""Access token JWT ký EdDSA (Ed25519), có kid để xoay khóa.

- Khóa PEM trong JWT_KEYS_DIR (mỗi file một khóa, kid = tên file). Ký bằng khóa mới nhất, xác minh bằng mọi khóa.
- Chỉ chấp nhận thuật toán EdDSA (từ chối alg=none / HS256...), kiểm tra chữ ký, exp, iss, aud và các claim bắt buộc.
"""
from __future__ import annotations

import logging
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

log = logging.getLogger(__name__)

ALGORITHM = "EdDSA"
REQUIRED_CLAIMS = ["sub", "org_id", "sid", "jti", "iss", "aud", "iat", "exp"]


@dataclass
class SigningKey:
    kid: str
    private: Ed25519PrivateKey
    mtime: float

    @property
    def public(self) -> Ed25519PublicKey:
        return self.private.public_key()


class KeyStore:
    def __init__(self, keys: list[SigningKey]):
        if not keys:
            raise RuntimeError("không có khóa ký JWT")
        # Khóa mới nhất (theo mtime rồi theo tên) dùng để ký.
        self.keys = sorted(keys, key=lambda k: (k.mtime, k.kid))
        self.by_kid = {k.kid: k for k in self.keys}

    @property
    def current(self) -> SigningKey:
        return self.keys[-1]

    @classmethod
    def load(cls, directory: str | Path, *, generate_if_missing: bool) -> KeyStore:
        d = Path(directory)
        keys: list[SigningKey] = []
        if d.is_dir():
            for p in sorted(d.glob("*.pem")):
                priv = serialization.load_pem_private_key(p.read_bytes(), password=None)
                if not isinstance(priv, Ed25519PrivateKey):
                    log.warning("bỏ qua %s: không phải khóa Ed25519", p.name)
                    continue
                keys.append(SigningKey(p.stem, priv, p.stat().st_mtime))
        if not keys:
            if not generate_if_missing:
                raise RuntimeError(f"không tìm thấy khóa Ed25519 trong {d} (tạo bằng: python -m apps.api.auth.jwt)")
            keys.append(generate_key(d))
        return cls(keys)


def generate_key(directory: str | Path) -> SigningKey:
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    kid = time.strftime("%Y%m%d") + "-" + secrets.token_hex(4)
    priv = Ed25519PrivateKey.generate()
    path = d / f"{kid}.pem"
    path.write_bytes(priv.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption()))
    path.chmod(0o600)
    log.info("đã tạo khóa JWT mới kid=%s", kid)
    return SigningKey(kid, priv, path.stat().st_mtime)


class TokenError(Exception):
    pass


class JWTService:
    def __init__(self, keys: KeyStore, issuer: str, audience: str, ttl_seconds: int):
        self.keys, self.issuer, self.audience, self.ttl = keys, issuer, audience, ttl_seconds

    def issue(self, *, user_id: str, org_id: str, plan: str, roles: list[str], sid: str, locale: str = "vi") -> str:
        now = int(time.time())
        claims = {
            "sub": str(user_id), "org_id": str(org_id), "plan": plan, "roles": roles, "sid": str(sid), "locale": locale,
            "jti": secrets.token_urlsafe(12), "iss": self.issuer, "aud": self.audience,
            "iat": now, "exp": now + self.ttl,
        }
        k = self.keys.current
        return jwt.encode(claims, k.private, algorithm=ALGORITHM, headers={"kid": k.kid})

    def verify(self, token: str) -> dict:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise TokenError("header không hợp lệ") from exc
        if header.get("alg") != ALGORITHM:
            raise TokenError("thuật toán không được chấp nhận")
        key = self.keys.by_kid.get(header.get("kid") or "")
        if key is None:
            raise TokenError("kid không xác định")
        try:
            return jwt.decode(token, key.public, algorithms=[ALGORITHM], audience=self.audience, issuer=self.issuer,
                              options={"require": REQUIRED_CLAIMS}, leeway=10)
        except jwt.PyJWTError as exc:
            raise TokenError(str(exc)) from exc


if __name__ == "__main__":  # tạo khóa mới để xoay vòng: python -m apps.api.auth.jwt
    import sys

    from apps.api.settings import get_settings

    logging.basicConfig(level=logging.INFO)
    k = generate_key(sys.argv[1] if len(sys.argv) > 1 else get_settings().JWT_KEYS_DIR)
    print(k.kid)
