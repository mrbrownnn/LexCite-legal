"""Ứng dụng FastAPI: `uvicorn apps.api.main:app`."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from neo4j.exceptions import ServiceUnavailable as Neo4jUnavailable
from starlette.exceptions import HTTPException as StarletteHTTPException

from apps.api.auth.jwks import build_jwks
from apps.api.auth.jwt import JWTService, KeyStore
from apps.api.billing.entitlements import EntitlementService, set_service
from apps.api.cache import HotCache, TTLCache
from apps.api.db import Database
from apps.api.email import make_email_sender
from apps.api.ephemeral import EphemeralStore, GuestQuota
from apps.api.errors import ApiError
from apps.api.i18n import BUNDLE_KEY, LOCALES, VERSION_KEY, catalog, missing_in_db, request_locale, tr
from apps.api.logging_setup import configure_logging
from apps.api.metrics import ObservabilityMiddleware, count_error, metrics_endpoint, record_api_error
from apps.api.middleware.body_limit import BodySizeLimitMiddleware
from apps.api.middleware.quota import Quota
from apps.api.middleware.rate_limit import IpRateLimitMiddleware, RateLimiter, RateLimitHeaderMiddleware
from apps.api.rag import RagService
from apps.api.routes import (
    account,
    admin,
    admin_ai,
    api_keys,
    auth,
    billing,
    billing_vn,
    chat,
    corpus,
    documents,
    events,
    guest,
    health,
    i18n,
    org,
    public_api,
    sales,
    sessions,
    share,
    watches,
)
from apps.api.sentry import init_sentry
from apps.api.settings import Settings, get_settings
from apps.api.signing import Signer
from apps.api.writebehind import WriteBehind
from core import telemetry
from core.security import set_canary

log = logging.getLogger("api")

STATUS_CODES = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed",
                409: "conflict", 413: "payload_too_large", 429: "rate_limited"}
STATUS_MESSAGES = {404: "err.notFound", 405: "err.methodNotAllowed", 401: "err.loginRequired",
                   403: "err.forbidden"}


async def _load_translations(st) -> None:
    """Nạp bản dịch từ DB và báo key thiếu (seed mới chưa được migrate nạp vào DB)."""
    try:
        missing = await missing_in_db(st.db)
        for loc, keys in missing.items():
            if keys:
                log.warning("ui_messages thiếu %d key cho %s (chạy python -m apps.api.migrate): %s", len(keys), loc,
                            ", ".join(keys[:20]))
        await catalog.load(st.db)
        catalog.version = await st.redis.get(VERSION_KEY)
        # Seed có thể vừa được migrate nạp lại: bỏ bundle cũ trong Redis.
        await st.redis.delete(*[BUNDLE_KEY.format(locale=loc) for loc in LOCALES])
    except Exception as exc:  # noqa: BLE001 - bảng chưa có (chưa migrate): dùng bản dịch trong seed
        log.warning("không nạp được bản dịch từ DB, dùng seed: %s", exc)


# API chỉ trả JSON / SSE / file tải về: CSP chặn mọi thứ. Trang tài liệu Swagger (chỉ ngoài prod) nạp script từ CDN
# nên không đặt CSP ở đó.
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
DOCS_PREFIXES = ("/api/docs", "/api/openapi.json")


def security_header_values(settings: Settings, path: str) -> dict[str, str]:
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Frame-Options": "DENY",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=(), browsing-topics=()",
        "Cross-Origin-Resource-Policy": "same-site",
    }
    if not path.startswith(DOCS_PREFIXES):
        headers["Content-Security-Policy"] = API_CSP
    if settings.is_prod:
        headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    return headers


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    settings.check_runtime()
    set_canary(settings.PROMPT_CANARY)
    configure_logging(settings.log_format, settings.LOG_LEVEL)
    telemetry.configure(endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT or None, trace_content=settings.TRACE_CONTENT)
    init_sentry(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        st = app.state
        st.db = Database(settings.DATABASE_URL)
        await st.db.connect()
        st.redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        st.entitlements = EntitlementService(st.db)
        set_service(st.entitlements)
        st.ratelimiter = RateLimiter(st.redis)
        st.quota = Quota(st.redis, st.db)
        st.cache = HotCache(st.redis, settings.CACHE_LOCAL_MAX, settings.CACHE_TTL_SECONDS)
        st.entitlements.on_plans_changed = lambda: st.cache.invalidate("plans")
        st.ephemeral = EphemeralStore(st.redis, settings)
        st.guest_quota = GuestQuota(st.redis, settings)
        st.writebehind = WriteBehind(st.redis, st.db, stream=settings.WRITE_BEHIND_STREAM,
                                     batch=settings.WRITE_BEHIND_BATCH, interval_ms=settings.WRITE_BEHIND_INTERVAL_MS,
                                     reclaim_ms=settings.WRITE_BEHIND_RECLAIM_MS,
                                     enabled=settings.WRITE_BEHIND_ENABLED)
        st.writebehind.start()
        st.background = set()
        await _load_translations(st)
        async def edge_reviews():
            from core.graph.review import load_edge_reviews

            async with st.db.system_tx() as conn:
                return await load_edge_reviews(conn)

        st.rag.edge_reviews = edge_reviews
        await st.rag.start()
        st.rag.on_reload = lambda: st.cache.invalidate("corpus")
        reload_task = asyncio.create_task(st.rag.listen_reload(st.redis))
        cache_task = asyncio.create_task(st.cache.listen())
        log.info("API sẵn sàng (ENV=%s)", settings.ENV)
        try:
            yield
        finally:
            reload_task.cancel()
            cache_task.cancel()
            if st.background:
                await asyncio.wait(st.background, timeout=30)
            await st.writebehind.stop()
            await st.redis.aclose()
            await st.rag.close()
            await st.db.close()
            telemetry.shutdown()

    docs = None if settings.is_prod else "/api/docs"
    app = FastAPI(title="LexCite API", version="1.0", lifespan=lifespan, docs_url=docs, redoc_url=None,
                  openapi_url=None if settings.is_prod else "/api/openapi.json")
    st = app.state
    st.settings = settings
    keys = KeyStore.load(settings.JWT_KEYS_DIR, generate_if_missing=settings.ENV in ("dev", "test"))
    st.keys = keys
    st.jwt = JWTService(keys, settings.JWT_ISSUER, settings.JWT_AUDIENCE, settings.ACCESS_TOKEN_TTL_SECONDS)
    st.email = make_email_sender(settings)
    st.signer = Signer.from_settings(settings, keys)
    st.local_cache = TTLCache(maxsize=10_000, ttl=60)
    st.rag = RagService(settings)

    # ---------------------------------------------------------------- lỗi theo hợp đồng
    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        record_api_error(request, exc)
        return JSONResponse(exc.body(request_locale(request)), status_code=exc.status, headers=exc.headers or None)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        details = [{"loc": list(e.get("loc", [])), "msg": e.get("msg", "")} for e in exc.errors()]
        return JSONResponse({"error": "validation_error", "message": tr("err.validation", request_locale(request)),
                             "details": details},
                            status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        code = STATUS_CODES.get(exc.status_code, "error")
        msg = exc.detail if isinstance(exc.detail, str) and exc.status_code not in STATUS_MESSAGES else \
            tr(STATUS_MESSAGES[exc.status_code], request_locale(request)) if exc.status_code in STATUS_MESSAGES \
            else str(exc.detail)
        return JSONResponse({"error": code, "message": msg}, status_code=exc.status_code,
                            headers=getattr(exc, "headers", None))

    @app.exception_handler(Neo4jUnavailable)
    async def graph_unavailable(request: Request, exc: Exception):
        log.error("Neo4j không truy cập được: %s %s: %s", request.method, request.url.path, exc)
        await count_error(getattr(request.app.state, "redis", None))
        return JSONResponse({"error": "service_unavailable", "message": tr("err.internal", request_locale(request))},
                            status_code=503, headers={"Retry-After": "10"})

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("lỗi không xử lý: %s %s", request.method, request.url.path)
        await count_error(getattr(request.app.state, "redis", None))
        return JSONResponse({"error": "internal_error", "message": tr("err.internal", request_locale(request))},
                            status_code=500)

    # ---------------------------------------------------------------- routes
    prefix = "/api/v1"
    for r in (auth, account, sessions, chat, documents, watches, billing, billing_vn, org, api_keys, admin, admin_ai,
              public_api, share, sales, i18n, guest, corpus, events):
        app.include_router(r.router, prefix=prefix)
    app.include_router(health.router)
    app.add_api_route("/metrics", metrics_endpoint, methods=["GET"], include_in_schema=False)

    @app.get("/.well-known/jwks.json", include_in_schema=False)
    async def jwks():
        return JSONResponse(build_jwks(keys), headers={"Cache-Control": "public, max-age=300"})

    # ---------------------------------------------------------------- middleware (thứ tự: ngoài cùng thêm sau cùng)
    app.add_middleware(RateLimitHeaderMiddleware)
    app.add_middleware(IpRateLimitMiddleware)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=(settings.MAX_UPLOAD_MB + 1) * 1024 * 1024)
    app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True,
                       allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
                       allow_headers=["Authorization", "Content-Type", "X-Guest-Token"],
                       expose_headers=["Retry-After", "X-RateLimit-Limit", "X-RateLimit-Remaining",
                                       "X-RateLimit-Reset", "Content-Disposition", "X-Trace-Id"])

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        if hasattr(request.app.state, "redis"):
            await catalog.refresh_if_stale(request.app.state)
        resp = await call_next(request)
        for k, v in security_header_values(settings, request.url.path).items():
            resp.headers.setdefault(k, v)
        return resp

    # Ngoài cùng: span HTTP gốc + X-Trace-Id + metric/log truy cập + đếm 5xx cho alert_check.py.
    app.add_middleware(ObservabilityMiddleware)

    return app


def __getattr__(name: str):
    # `uvicorn apps.api.main:app`: tạo app khi được truy cập lần đầu (import module không tốn tài nguyên).
    if name == "app":
        globals()["app"] = create_app()
        return globals()["app"]
    raise AttributeError(name)
