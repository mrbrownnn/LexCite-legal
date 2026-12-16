"""JWKS công khai: mọi khóa đang dùng để xác minh (cho phép xoay khóa không làm rơi phiên)."""
from __future__ import annotations

import json

from jwt.algorithms import OKPAlgorithm

from apps.api.auth.jwt import ALGORITHM, KeyStore


def build_jwks(keys: KeyStore) -> dict:
    out = []
    for k in reversed(keys.keys):
        jwk = json.loads(OKPAlgorithm.to_jwk(k.public))
        jwk.update(kid=k.kid, use="sig", alg=ALGORITHM)
        out.append(jwk)
    return {"keys": out}
