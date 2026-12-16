"""Giới hạn tốc độ: token bucket trong Redis (script Lua, nguyên tử), theo người dùng, theo tổ chức và theo API key.

Gắn header X-RateLimit-* vào phản hồi (kể cả SSE) qua RateLimitHeaderMiddleware.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from apps.api.errors import ApiError

# KEYS[1] = bucket; ARGV = capacity, refill_per_sec, cost. Đồng hồ lấy từ Redis TIME.
TOKEN_BUCKET_LUA = """
local key = KEYS[1]
local capacity = tonumber(ARGV[1])
local rate = tonumber(ARGV[2])
local cost = tonumber(ARGV[3])
local t = redis.call('TIME')
local now = tonumber(t[1]) + tonumber(t[2]) / 1000000
local data = redis.call('HMGET', key, 'tokens', 'ts')
local tokens = tonumber(data[1])
local ts = tonumber(data[2])
if tokens == nil then tokens = capacity; ts = now end
tokens = math.min(capacity, tokens + math.max(0, now - ts) * rate)
local allowed = 0
local retry_after = 0
if tokens >= cost then
  tokens = tokens - cost
  allowed = 1
else
  retry_after = (cost - tokens) / rate
end
redis.call('HSET', key, 'tokens', tokens, 'ts', now)
redis.call('EXPIRE', key, math.ceil(capacity / rate) + 60)
local reset = (capacity - tokens) / rate
return {allowed, tostring(tokens), tostring(retry_after), tostring(reset)}
"""


@dataclass
class BucketResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after: float
    reset: float


class RateLimiter:
    def __init__(self, redis):
        self.redis = redis
        self._script = redis.register_script(TOKEN_BUCKET_LUA)

    async def hit(self, key: str, per_minute: int, cost: int = 1) -> BucketResult:
        per_minute = max(1, int(per_minute))
        allowed, tokens, retry, reset = await self._script(keys=[f"rl:{key}"], args=[per_minute, per_minute / 60.0,
                                                                                         cost])
        return BucketResult(bool(int(allowed)), per_minute, math.floor(float(tokens)), float(retry),
                            float(reset))

    async def enforce(self, request, buckets: list[tuple[str, int]]) -> BucketResult:
        """Trừ một lượt ở mọi bucket; bucket hẹp nhất quyết định header. Vượt -> 429 rate_limited."""
        results = [await self.hit(k, n) for k, n in buckets]
        shown = min(results, key=lambda r: (r.allowed, r.remaining))
        headers = rate_headers(shown)
        request.state.ratelimit_headers = headers
        denied = [r for r in results if not r.allowed]
        if denied:
            retry = max(1, math.ceil(max(r.retry_after for r in denied)))
            raise ApiError(429, "rate_limited", f"Bạn gửi câu hỏi quá nhanh. Vui lòng thử lại sau {retry} giây.",
                           headers={**headers, "Retry-After": str(retry)}, retry_after=retry)
        return shown


def rate_headers(r: BucketResult) -> dict[str, str]:
    return {"X-RateLimit-Limit": str(r.limit), "X-RateLimit-Remaining": str(max(0, r.remaining)),
            "X-RateLimit-Reset": str(math.ceil(r.reset))}


class RateLimitHeaderMiddleware:
    """ASGI thuần: thêm header từ request.state.ratelimit_headers vào http.response.start (hoạt động cả với stream)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                hdrs = (scope.get("state") or {}).get("ratelimit_headers")
                if hdrs:
                    existing = {k.lower() for k, _ in message.get("headers", [])}
                    extra = [(k.lower().encode(), v.encode()) for k, v in hdrs.items()
                             if k.lower().encode() not in existing]
                    message = {**message, "headers": list(message.get("headers", [])) + extra}
            await send(message)

        await self.app(scope, receive, send_wrapper)
