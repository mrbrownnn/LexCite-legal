"""Giới hạn tốc độ: token bucket trong Redis (script Lua, nguyên tử).

- `RateLimiter`: bucket theo người dùng / tổ chức / API key (route chat) và theo IP (middleware). Mỗi lượt có thể
  tốn nhiều token (câu trả lời dùng model dự phòng tốn FALLBACK_COST_WEIGHT lượt, trừ sau khi biết).
- Redis lỗi: không chặn cả trang (fail-open) mà chuyển sang bucket cục bộ trong tiến trình (giới hạn theo replica),
  ghi log + bộ đếm `ratelimit_redis_fallback`.
- `IpRateLimitMiddleware`: bucket theo IP cho request chưa đăng nhập (nhóm auth / register / public / sales / guest /
  anon) + trần thô cho request có token + số luồng SSE đồng thời mỗi IP. IPv6 gom theo /64.
- Header X-RateLimit-* gắn vào phản hồi (kể cả SSE) qua RateLimitHeaderMiddleware; vượt giới hạn -> 429
  `rate_limited` kèm Retry-After.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import time
from collections import OrderedDict
from dataclasses import dataclass

from redis.exceptions import RedisError

from apps.api.errors import ApiError
from apps.api.metrics import incr_local
from apps.api.net import ip_bucket, scope_client_ip

log = logging.getLogger(__name__)

REDIS_DOWN = (RedisError, OSError, asyncio.TimeoutError)

# KEYS[1] = bucket; ARGV = capacity, refill_per_sec, cost, debit (1 = luôn trừ, cho phép âm tới -capacity).
# Đồng hồ lấy từ Redis TIME.
TOKEN_BUCKET_LUA = """
local key = KEYS[1]
local capacity = tonumber(ARGV[1])
local rate = tonumber(ARGV[2])
local cost = tonumber(ARGV[3])
local debit = tonumber(ARGV[4])
local t = redis.call('TIME')
local now = tonumber(t[1]) + tonumber(t[2]) / 1000000
local data = redis.call('HMGET', key, 'tokens', 'ts')
local tokens = tonumber(data[1])
local ts = tonumber(data[2])
if tokens == nil then tokens = capacity; ts = now end
tokens = math.min(capacity, tokens + math.max(0, now - ts) * rate)
local allowed = 0
local retry_after = 0
if debit == 1 then
  tokens = math.max(-capacity, tokens - cost)
  allowed = 1
elseif tokens >= cost then
  tokens = tokens - cost
  allowed = 1
else
  retry_after = (cost - tokens) / rate
end
redis.call('HSET', key, 'tokens', tokens, 'ts', now)
redis.call('EXPIRE', key, math.ceil(2 * capacity / rate) + 60)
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


class LocalBuckets:
    """Token bucket trong tiến trình (dự phòng khi Redis lỗi). Giới hạn số khóa (LRU) để không phình bộ nhớ."""

    def __init__(self, max_keys: int = 50_000):
        self.max_keys = max_keys
        self._b: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def hit(self, key: str, capacity: int, rate: float, cost: float, debit: bool = False) -> BucketResult:
        now = time.monotonic()
        tokens, ts = self._b.pop(key, (float(capacity), now))
        tokens = min(capacity, tokens + max(0.0, now - ts) * rate)
        allowed, retry = True, 0.0
        if debit:
            tokens = max(-capacity, tokens - cost)
        elif tokens >= cost:
            tokens -= cost
        else:
            allowed, retry = False, (cost - tokens) / rate
        self._b[key] = (tokens, now)
        while len(self._b) > self.max_keys:
            self._b.popitem(last=False)
        return BucketResult(allowed, capacity, math.floor(tokens), retry, (capacity - tokens) / rate)


class RateLimiter:
    def __init__(self, redis):
        self.redis = redis
        self._script = redis.register_script(TOKEN_BUCKET_LUA)
        self.local = LocalBuckets()
        self._concurrent: dict[str, int] = {}
        self._last_warn = 0.0

    def _degraded(self, exc: BaseException) -> None:
        incr_local("ratelimit_redis_fallback")
        now = time.monotonic()
        if now - self._last_warn > 30:
            self._last_warn = now
            log.warning("Redis lỗi khi giới hạn tốc độ (%s): dùng bucket cục bộ trong tiến trình", exc)

    async def hit(self, key: str, limit: int, cost: int = 1, period: float = 60.0, debit: bool = False) -> BucketResult:
        """`limit` lượt mỗi `period` giây (cũng là sức chứa: cho phép dồn cả `limit` lượt một lúc)."""
        limit = max(1, int(limit))
        rate = limit / float(period)
        try:
            allowed, tokens, retry, reset = await self._script(keys=[f"rl:{key}"],
                                                               args=[limit, rate, cost, 1 if debit else 0])
        except REDIS_DOWN as exc:
            self._degraded(exc)
            return self.local.hit(key, limit, rate, cost, debit)
        return BucketResult(bool(int(allowed)), limit, math.floor(float(tokens)), float(retry), float(reset))

    async def debit(self, key: str, limit: int, cost: int, period: float = 60.0) -> None:
        """Trừ thêm sau khi biết chi phí thật (có thể làm bucket âm: lượt sau phải đợi lâu hơn)."""
        if cost > 0:
            await self.hit(key, limit, cost, period, debit=True)

    async def enforce(self, request, buckets: list[tuple], cost: int = 1,
                      message: str = "err.rateLimited") -> BucketResult:
        """Trừ `cost` lượt ở mọi bucket (key, limit[, period]); bucket hẹp nhất quyết định header. Vượt -> 429."""
        results = [await self.hit(b[0], b[1], cost, b[2] if len(b) > 2 else 60.0) for b in buckets]
        shown = min(results, key=lambda r: (r.allowed, r.remaining))
        headers = rate_headers(shown)
        request.state.ratelimit_headers = headers
        denied = [r for r in results if not r.allowed]
        if denied:
            retry = max(1, math.ceil(max(r.retry_after for r in denied)))
            raise ApiError(429, "rate_limited", message, params={"seconds": retry},
                           headers={**headers, "Retry-After": str(retry)}, retry_after=retry)
        return shown

    # ---- số luồng đồng thời
    async def acquire(self, key: str, limit: int, ttl: int = 900) -> bool:
        k = f"conc:{key}"
        try:
            pipe = self.redis.pipeline()
            pipe.incr(k)
            pipe.expire(k, ttl)
            n, _ = await pipe.execute()
            if n > limit:
                await self.redis.decr(k)
                return False
            return True
        except REDIS_DOWN as exc:
            self._degraded(exc)
            n = self._concurrent.get(k, 0)
            if n >= limit:
                return False
            self._concurrent[k] = n + 1
            return True

    async def release(self, key: str) -> None:
        k = f"conc:{key}"
        if self._concurrent.get(k):
            self._concurrent[k] -= 1
            if not self._concurrent[k]:
                del self._concurrent[k]
            return
        try:
            if await self.redis.decr(k) < 0:
                await self.redis.delete(k)
        except REDIS_DOWN as exc:
            self._degraded(exc)


def rate_headers(r: BucketResult) -> dict[str, str]:
    return {"X-RateLimit-Limit": str(r.limit), "X-RateLimit-Remaining": str(max(0, r.remaining)),
            "X-RateLimit-Reset": str(math.ceil(max(0.0, r.reset)))}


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


# ---------------------------------------------------------------------- theo IP
API = "/api/v1"
AUTH_PATHS = re.compile(rf"^{API}/auth/(login|refresh|logout|verify-email|resend-verification|forgot-password|"
                        r"reset-password|challenge|google/start|google/callback)$")
PUBLIC_PATHS = re.compile(rf"^({API}/(plans|share/[^/]+|corpus(/.*)?|i18n(/.*)?|status(/.*)?)|/\.well-known/.*)$")
WEBHOOK_PATHS = re.compile(rf"^{API}/billing/(webhook/(stripe|payos)|ipn/vnpay)$")
SSE_PATHS = re.compile(rf"^{API}/(guest/)?conversations/[^/]+/messages$")
EXEMPT = {"/healthz", "/readyz"}


def classify(method: str, path: str, has_token: bool, s) -> tuple[str, int, float] | None:
    """Nhóm giới hạn (tên, số lượt, chu kỳ giây) của một request; None = không giới hạn theo IP."""
    if path in EXEMPT or method == "OPTIONS":
        return None
    if path == f"{API}/auth/register":
        return "register", s.ip_limit(s.RL_REGISTER_PER_HOUR), 3600.0
    if AUTH_PATHS.match(path):
        return "auth", s.ip_limit(s.RL_AUTH_PER_MIN), 60.0
    if path.startswith(f"{API}/guest/"):
        return "guest", s.ip_limit(s.RL_GUEST_PER_MIN), 60.0
    if path.startswith(f"{API}/sales/"):
        return "sales", s.ip_limit(s.RL_SALES_PER_MIN), 60.0
    if WEBHOOK_PATHS.match(path):
        return "webhook", s.ip_limit(s.RL_WEBHOOK_PER_MIN), 60.0
    if method in ("GET", "HEAD") and PUBLIC_PATHS.match(path):
        return "public", s.ip_limit(s.RL_PUBLIC_PER_MIN), 60.0
    if has_token:
        return "authed", s.ip_limit(s.RL_AUTHED_IP_PER_MIN), 60.0
    return "anon", s.ip_limit(s.RL_ANON_PER_MIN), 60.0


def _has_token(scope) -> bool:
    for k, v in scope.get("headers") or []:
        if k == b"authorization" and v[:7].lower() == b"bearer ":
            return True
    return False


async def _send_429(scope, send, headers: dict[str, str], key: str, retry: int) -> None:
    from starlette.requests import Request

    from apps.api.i18n import request_locale
    from apps.api.metrics import RATE_LIMITED

    RATE_LIMITED.labels("ip").inc()
    err = ApiError(429, "rate_limited", key, params={"seconds": retry}, retry_after=retry)
    body = json.dumps(err.body(request_locale(Request(scope))), ensure_ascii=False).encode()
    hdrs = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    hdrs += [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    await send({"type": "http.response.start", "status": 429, "headers": hdrs})
    await send({"type": "http.response.body", "body": body})


class IpRateLimitMiddleware:
    """ASGI thuần: bucket theo IP (trước khi chạm DB) và giới hạn số luồng SSE đồng thời mỗi IP."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        app_state = scope["app"].state
        s = app_state.settings
        limiter: RateLimiter | None = getattr(app_state, "ratelimiter", None)
        if not s.IP_RATE_LIMIT_ENABLED or limiter is None:
            return await self.app(scope, receive, send)
        method, path = scope["method"], scope["path"]
        group = classify(method, path, _has_token(scope), s)
        if group is None:
            return await self.app(scope, receive, send)
        ipb = ip_bucket(scope_client_ip(scope, tuple(s.TRUSTED_PROXIES)))
        name, limit, period = group
        r = await limiter.hit(f"ip:{name}:{ipb}", limit, 1, period)
        headers = rate_headers(r)
        if not r.allowed:
            retry = max(1, math.ceil(r.retry_after))
            return await _send_429(scope, send, {**headers, "Retry-After": str(retry)}, "err.rateLimited", retry)
        scope.setdefault("state", {})["ratelimit_headers"] = headers
        if not (method == "POST" and SSE_PATHS.match(path)):
            return await self.app(scope, receive, send)
        key = f"sse:{ipb}"
        cap = s.ip_limit(s.SSE_MAX_CONCURRENT_PER_IP)
        if not await limiter.acquire(key, cap):
            return await _send_429(scope, send, {"Retry-After": "5"}, "err.tooManyStreams", 5)
        try:
            await self.app(scope, receive, send)
        finally:
            await limiter.release(key)
