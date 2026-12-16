"""Bộ đếm lỗi trong Redis cho scripts/alert_check.py: `metrics:errors:<YYYYMMDDHH>` (UTC, sống 48 giờ)."""
from __future__ import annotations

import logging
from datetime import UTC, datetime

log = logging.getLogger(__name__)


async def count_error(redis) -> None:
    if redis is None:
        return
    key = f"metrics:errors:{datetime.now(UTC):%Y%m%d%H}"
    try:
        pipe = redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, 48 * 3600)
        await pipe.execute()
    except Exception as exc:  # noqa: BLE001 - đếm lỗi không được gây lỗi
        log.debug("không ghi được metrics: %s", exc)


class ErrorCounterMiddleware:
    """ASGI thuần: đếm mọi phản hồi 5xx."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        app = scope.get("app")

        async def send_wrapper(message):
            if message["type"] == "http.response.start" and message.get("status", 200) >= 500:
                await count_error(getattr(getattr(app, "state", None), "redis", None))
            await send(message)

        await self.app(scope, receive, send_wrapper)
