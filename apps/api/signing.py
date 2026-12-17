"""Ký HMAC-SHA256 cho token ngắn hạn không lưu DB (thử thách đăng ký, token khách dùng thử).

Bí mật: APP_SECRET nếu đặt; không thì dẫn xuất từ các khóa JWT (mọi replica dùng chung thư mục khóa). Ký bằng bí mật
mới nhất, xác minh bằng mọi bí mật (xoay khóa JWT không làm hỏng token đang dùng).
"""
from __future__ import annotations

import base64
import hashlib
import hmac

from cryptography.hazmat.primitives import serialization


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


class Signer:
    def __init__(self, secrets: list[bytes]):
        if not secrets:
            raise ValueError("cần ít nhất một bí mật")
        self.secrets = secrets  # phần tử cuối dùng để ký

    @classmethod
    def from_settings(cls, settings, keystore) -> Signer:
        if settings.APP_SECRET:
            return cls([settings.APP_SECRET.encode()])
        out = []
        for k in keystore.keys:
            raw = k.private.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                          serialization.NoEncryption())
            out.append(hashlib.sha256(b"legal-app-hmac:" + raw).digest())
        return cls(out)

    def _mac(self, secret: bytes, purpose: str, payload: str) -> str:
        return _b64(hmac.new(secret, f"{purpose}|{payload}".encode(), hashlib.sha256).digest()[:24])

    def sign(self, purpose: str, payload: str) -> str:
        return f"{payload}.{self._mac(self.secrets[-1], purpose, payload)}"

    def verify(self, purpose: str, token: str) -> str | None:
        """Trả về payload nếu chữ ký đúng (so sánh thời gian hằng), ngược lại None."""
        payload, _, mac = (token or "").rpartition(".")
        if not payload or not mac:
            return None
        for s in self.secrets:
            if hmac.compare_digest(self._mac(s, purpose, payload), mac):
                return payload
        return None
