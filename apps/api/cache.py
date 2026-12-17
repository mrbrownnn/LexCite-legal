"""Cache đọc cho dữ liệu công khai đọc nhiều: LRU có TTL trong tiến trình + Redis dùng chung giữa các replica.

    data = await st.cache.get_or_load("plans", "public", loader)
    await st.cache.invalidate("plans")              # cả namespace
    await st.cache.invalidate("share", token)       # một khóa

Huỷ cache: xóa khóa Redis rồi phát `cache:invalidate` để mọi replica xóa bản trong tiến trình (TTL ngắn là lưới an
toàn khi lỡ một thông điệp). Redis lỗi: chỉ dùng tầng trong tiến trình, không bao giờ làm hỏng request.
Giá trị phải tuần tự hóa được bằng JSON.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi.encoders import jsonable_encoder

from apps.api.metrics import incr_local

log = logging.getLogger(__name__)

CHANNEL = "cache:invalidate"
_MISS = object()


class TTLCache:
    """LRU giới hạn số mục, mỗi mục có hạn sống. Không an toàn đa luồng (dùng trong một event loop)."""

    def __init__(self, maxsize: int = 1024, ttl: float = 60.0):
        self.maxsize, self.ttl = maxsize, ttl
        self._d: OrderedDict[str, tuple[float, Any]] = OrderedDict()

    def get(self, key: str, default: Any = None) -> Any:
        item = self._d.get(key)
        if item is None:
            return default
        exp, value = item
        if exp < time.monotonic():
            del self._d[key]
            return default
        self._d.move_to_end(key)
        return value

    def set(self, key: str, value: Any, ttl: float | None = None) -> None:
        self._d[key] = (time.monotonic() + (self.ttl if ttl is None else ttl), value)
        self._d.move_to_end(key)
        while len(self._d) > self.maxsize:
            self._d.popitem(last=False)

    def delete(self, key: str) -> None:
        self._d.pop(key, None)

    def delete_prefix(self, prefix: str) -> int:
        keys = [k for k in self._d if k.startswith(prefix)]
        for k in keys:
            del self._d[k]
        return len(keys)

    def clear(self) -> None:
        self._d.clear()

    def __len__(self) -> int:
        return len(self._d)


class HotCache:
    def __init__(self, redis, maxsize: int = 2048, ttl: float = 60.0):
        self.redis = redis
        self.ttl = ttl
        self.local = TTLCache(maxsize, ttl)
        self._locks: dict[str, asyncio.Lock] = {}

    @staticmethod
    def _k(ns: str, key: str) -> str:
        return f"{ns}:{key}"

    async def get_or_load(self, ns: str, key: str, loader: Callable[[], Awaitable[Any]], ttl: float | None = None):
        k = self._k(ns, key)
        v = self.local.get(k, _MISS)
        if v is not _MISS:
            incr_local("cache_hit_local")
            return v
        lock = self._locks.setdefault(k, asyncio.Lock())
        async with lock:  # một request nạp, các request đồng thời chờ kết quả
            v = self.local.get(k, _MISS)
            if v is not _MISS:
                return v
            try:
                raw = await self.redis.get(f"cache:{k}")
            except Exception as exc:  # noqa: BLE001 - Redis lỗi: bỏ qua tầng Redis
                log.debug("cache redis get lỗi: %s", exc)
                raw = None
            if raw is not None:
                v = json.loads(raw)
                incr_local("cache_hit_redis")
            else:
                incr_local("cache_miss")
                v = jsonable_encoder(await loader())  # cùng dạng với bản đọc từ Redis
                try:
                    await self.redis.set(f"cache:{k}", json.dumps(v, ensure_ascii=False, default=str),
                                         ex=int(ttl or self.ttl))
                except Exception as exc:  # noqa: BLE001
                    log.debug("cache redis set lỗi: %s", exc)
            self.local.set(k, v, ttl)
        self._locks.pop(k, None)
        return v

    async def invalidate(self, ns: str, key: str | None = None) -> None:
        prefix = self._k(ns, key) if key is not None else f"{ns}:"
        self._drop_local(ns, key)
        try:
            if key is not None:
                await self.redis.delete(f"cache:{prefix}")
            else:
                async for rk in self.redis.scan_iter(f"cache:{prefix}*", count=500):
                    await self.redis.delete(rk)
            await self.redis.publish(CHANNEL, json.dumps({"ns": ns, "key": key}))
        except Exception as exc:  # noqa: BLE001
            log.warning("không huỷ được cache Redis %s: %s", prefix, exc)

    def _drop_local(self, ns: str, key: str | None) -> None:
        if key is None:
            self.local.delete_prefix(f"{ns}:")
        else:
            self.local.delete(self._k(ns, key))

    async def listen(self) -> None:
        """Nghe `cache:invalidate` từ replica khác; chạy nền suốt vòng đời app."""
        while True:
            try:
                pubsub = self.redis.pubsub()
                await pubsub.subscribe(CHANNEL)
                async for msg in pubsub.listen():
                    if msg.get("type") != "message":
                        continue
                    try:
                        data = json.loads(msg.get("data") or "{}")
                    except ValueError:
                        continue
                    if data.get("ns"):
                        self._drop_local(data["ns"], data.get("key"))
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - mất kết nối Redis: xóa sạch tầng cục bộ rồi thử lại
                self.local.clear()
                log.warning("nghe %s lỗi: %s; thử lại sau 5 giây", CHANNEL, exc)
                await asyncio.sleep(5)
