"""Metric vận hành của API.

- Bộ đếm lỗi trong Redis cho scripts/alert_check.py: `metrics:errors:<YYYYMMDDHH>` (5xx) và
  `metrics:webhook_errors:<YYYYMMDDHH>` (webhook/IPN thanh toán trả >= 400), UTC, sống 48 giờ.
- Prometheus (`GET /metrics`): HTTP theo route template, giới hạn tốc độ, hạn mức, job; metric khối AI định nghĩa ở
  core/telemetry.py. Bảo vệ bằng METRICS_TOKEN (Bearer) hoặc chỉ mở cho mạng nội bộ khi không đặt token.
- ObservabilityMiddleware: span HTTP gốc (OpenTelemetry), header X-Trace-Id, metric HTTP, log truy cập có cấu trúc.
"""
from __future__ import annotations

import hmac
import ipaddress
import json
import logging
import re
import time
from datetime import UTC, datetime

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.requests import Request
from starlette.responses import Response

from apps.api.logging_setup import bind_log_context, reset_log_context
from core import telemetry

log = logging.getLogger(__name__)
access_log = logging.getLogger("api.access")

HTTP_REQUESTS = Counter("http_requests_total", "Yêu cầu HTTP", ["method", "route", "status"])
HTTP_SECONDS = Histogram("http_request_duration_seconds", "Độ trễ HTTP (tới khi gửi xong phản hồi, kể cả SSE)",
                         ["method", "route"], buckets=telemetry.STAGE_BUCKETS)
HTTP_INFLIGHT = Gauge("http_requests_in_progress", "Yêu cầu HTTP đang xử lý")
RATE_LIMITED = Counter("rate_limit_rejections_total", "Yêu cầu bị chặn bởi giới hạn tốc độ (429)", ["route"])
QUOTA_EXHAUSTED = Counter("quota_exhausted_total", "Yêu cầu bị chặn vì hết hạn mức ngày")
JOB_SECONDS = Histogram("job_duration_seconds", "Thời gian chạy job / tác vụ nền", ["job"],
                        buckets=telemetry.STAGE_BUCKETS + (300, 900, 1800, 3600))
JOB_RUNS = Counter("job_runs_total", "Số lần chạy job", ["job", "result"])
JOB_LAST_SUCCESS = Gauge("job_last_success_timestamp_seconds", "Lần chạy thành công gần nhất (job cron)", ["job"])
JOB_LAST_DURATION = Gauge("job_last_duration_seconds", "Thời gian lần chạy gần nhất (job cron)", ["job"])
BACKGROUND_TASKS = Gauge("background_tasks_in_progress", "Tác vụ trả lời đang chạy nền")
LLM_COST_CAP = Gauge("llm_daily_cost_cap_usd", "Trần chi phí LLM mỗi ngày (LLM_DAILY_COST_CAP_USD)")
LLM_COST_CAP_HITS = Counter("llm_cost_cap_hits_total",
                            "Câu hỏi gặp trần chi phí LLM ngày (action: retrieval_only | reject)", ["path", "action"])
PII_MASKED = Counter("pii_masked_total", "PII bị che trong câu hỏi trước khi gửi LLM", ["kind"])
RAG_TRACES_SAVED = Counter("rag_traces_saved_total", "Dòng rag_traces đã ghi", ["reason"])

JOBS_KEY = "metrics:jobs"   # hash Redis: job -> {"ts", "duration", "ok"} do job cron ghi (khác tiến trình API)
_PRIVATE_NETS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
                                                     "127.0.0.0/8", "::1/128", "fc00::/7")]

# Bộ đếm trong tiến trình (vẫn đếm được khi Redis lỗi): /readyz -> "counters" và Prometheus `api_events_total`.
# Tên: ratelimit_redis_fallback, writebehind_flushed/_direct/_dead, cache_hit_local/_redis, cache_miss.
LOCAL_COUNTERS: dict[str, int] = {}
API_EVENTS = Counter("api_events_total", "Sự kiện nội bộ: dự phòng giới hạn tốc độ, ghi trễ, cache", ["name"])


def incr_local(name: str, n: int = 1) -> None:
    LOCAL_COUNTERS[name] = LOCAL_COUNTERS.get(name, 0) + n
    API_EVENTS.labels(name).inc(n)


# ---------------------------------------------------------------------------- Redis (alert_check.py)
WEBHOOK_PATH = re.compile(r"/billing/(webhook/[a-z]+|ipn/[a-z]+)$")


async def count_error(redis, kind: str = "errors") -> None:
    """INCR `metrics:<kind>:<YYYYMMDDHH>` (UTC, sống 48 giờ). kind: errors (5xx) | webhook_errors."""
    if redis is None:
        return
    key = f"metrics:{kind}:{datetime.now(UTC):%Y%m%d%H}"
    try:
        pipe = redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, 48 * 3600)
        await pipe.execute()
    except Exception as exc:  # noqa: BLE001 - đếm lỗi không được gây lỗi
        log.debug("không ghi được metrics: %s", exc)


async def record_job_run(redis, job: str, seconds: float, ok: bool) -> None:
    """Job cron (tiến trình riêng) ghi lần chạy vào Redis để /metrics của API phơi ra."""
    JOB_SECONDS.labels(job).observe(seconds)
    JOB_RUNS.labels(job, "ok" if ok else "error").inc()
    if redis is None:
        return
    try:
        await redis.hset(JOBS_KEY, job, json.dumps({"ts": time.time(), "duration": seconds, "ok": ok}))
    except Exception as exc:  # noqa: BLE001
        log.debug("không ghi được job metrics: %s", exc)


async def _refresh_job_gauges(redis) -> None:
    if redis is None:
        return
    try:
        data = await redis.hgetall(JOBS_KEY)
    except Exception as exc:  # noqa: BLE001
        log.debug("không đọc được job metrics: %s", exc)
        return
    for job, raw in (data or {}).items():
        try:
            d = json.loads(raw)
        except ValueError:
            continue
        name = job.decode() if isinstance(job, bytes) else job
        JOB_LAST_DURATION.labels(name).set(float(d.get("duration") or 0))
        if d.get("ok"):
            JOB_LAST_SUCCESS.labels(name).set(float(d.get("ts") or 0))


def record_api_error(request, exc) -> None:
    """429 theo mã lỗi: rate_limited (giới hạn tốc độ, mọi loại bucket) / quota_exceeded (hết hạn mức ngày)."""
    if getattr(exc, "status", None) != 429:
        return
    if exc.error == "quota_exceeded":
        QUOTA_EXHAUSTED.inc()
    else:
        RATE_LIMITED.labels(route_template(request.scope)).inc()


# ---------------------------------------------------------------------------- /metrics
def metrics_allowed(request) -> bool:
    """Có METRICS_TOKEN: bắt buộc Bearer đúng token. Không có: chỉ địa chỉ nội bộ (mạng compose, localhost)."""
    token = request.app.state.settings.METRICS_TOKEN
    if token:
        h = request.headers.get("authorization") or ""
        scheme, _, given = h.partition(" ")
        return scheme.lower() == "bearer" and hmac.compare_digest(given.strip().encode(), token.encode())
    host = request.client.host if request.client else ""
    if request.headers.get("x-forwarded-for"):  # đi qua reverse proxy công khai -> không coi là nội bộ
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host in ("testclient", "localhost")
    return any(ip in n for n in _PRIVATE_NETS)


async def metrics_endpoint(request: Request) -> Response:
    if not metrics_allowed(request):
        return Response(status_code=404)
    st = request.app.state
    LLM_COST_CAP.set(st.settings.LLM_DAILY_COST_CAP_USD)
    BACKGROUND_TASKS.set(len(getattr(st, "background", ()) or ()))
    await _refresh_job_gauges(getattr(st, "redis", None))
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


# ---------------------------------------------------------------------------- middleware
def route_template(scope) -> str:
    """Route template đầy đủ (giới hạn số nhãn Prometheus), ví dụ /api/v1/conversations/{conv_id}/messages."""
    route = scope.get("route")
    if route is None:
        return "unmatched"
    eff = (scope.get("fastapi") or {}).get("effective_route_context")  # FastAPI mới: route con không kèm tiền tố
    path = getattr(eff, "path_format", None)
    if path:
        return path
    path = getattr(route, "path_format", None) or getattr(route, "path", None) or ""
    full = scope.get("path", "")
    if path and full.endswith(path.split("{", 1)[0].rstrip("/")) and "{" not in path:
        return full if full.endswith(path) else path
    # Dự phòng: thay giá trị tham số đường dẫn bằng {tên} trong đường dẫn thật.
    segs = full.split("/")
    for name, value in (scope.get("path_params") or {}).items():
        segs = [f"{{{name}}}" if seg == str(value) else seg for seg in segs]
    return "/".join(segs) or path or "unmatched"


class ObservabilityMiddleware:
    """ASGI thuần (hoạt động với SSE): span `HTTP <method> <route>`, X-Trace-Id, metric và log truy cập.

    Lỗi 5xx còn được đếm vào Redis cho alert_check.py (thay ErrorCounterMiddleware cũ).
    """

    SKIP = frozenset({"/metrics", "/healthz", "/api/healthz"})

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        app = scope.get("app")
        method = scope.get("method", "GET")
        tracer = telemetry.get_tracer()
        span = tracer.start_span(f"HTTP {method}", kind=telemetry.trace.SpanKind.SERVER,
                                 attributes={"http.request.method": method, "url.scheme": scope.get("scheme", "http")})
        ctx_token = telemetry.otel_context.attach(telemetry.context_with(span))
        trace_id = telemetry.trace_id_hex(span) or ""
        log_token = bind_log_context(trace_id=trace_id, method=method)
        status = {"code": 500}
        t0 = time.perf_counter()
        HTTP_INFLIGHT.inc()

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status["code"] = message.get("status", 200)
                if trace_id:
                    message = {**message, "headers": [*message.get("headers", []),
                                                      (b"x-trace-id", trace_id.encode())]}
                redis = getattr(getattr(app, "state", None), "redis", None)
                if status["code"] >= 500:
                    await count_error(redis)
                # Webhook/IPN của cổng thanh toán bị từ chối (chữ ký sai, lỗi xử lý): cổng sẽ gọi lại rồi bỏ cuộc.
                if status["code"] >= 400 and WEBHOOK_PATH.search(scope.get("path", "")):
                    await count_error(redis, "webhook_errors")
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except BaseException as exc:
            span.record_exception(exc)
            raise
        finally:
            HTTP_INFLIGHT.dec()
            elapsed = time.perf_counter() - t0
            route = route_template(scope)
            code = status["code"]
            span.update_name(f"HTTP {method} {route}")
            span.set_attributes({"http.route": route, "http.response.status_code": code})
            if code >= 500:
                span.set_status(telemetry.trace.Status(telemetry.trace.StatusCode.ERROR))
            span.end()
            telemetry.otel_context.detach(ctx_token)
            if route not in self.SKIP:
                HTTP_REQUESTS.labels(method, route, str(code)).inc()
                HTTP_SECONDS.labels(method, route).observe(elapsed)
                auth = (scope.get("state") or {}).get("auth")
                access_log.info("%s %s %s %.1fms", method, route, code, elapsed * 1000,
                                extra={"route": route, "status": code, "duration_ms": round(elapsed * 1000, 1),
                                       "http_method": method, "org_id": getattr(auth, "org_id", None)})
            reset_log_context(log_token)
