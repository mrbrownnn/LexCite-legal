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
from starlette.exceptions import HTTPException as StarletteHTTPException

from apps.api.auth.jwks import build_jwks
from apps.api.auth.jwt import JWTService, KeyStore
from apps.api.billing.entitlements import EntitlementService, set_service
from apps.api.db import Database
from apps.api.email import make_email_sender
from apps.api.errors import ApiError
from apps.api.metrics import ErrorCounterMiddleware, count_error
from apps.api.middleware.body_limit import BodySizeLimitMiddleware
from apps.api.middleware.quota import Quota
from apps.api.middleware.rate_limit import RateLimiter, RateLimitHeaderMiddleware
from apps.api.pii import install_pii_filter
from apps.api.rag import RagService
from apps.api.routes import (
    account,
    admin,
    api_keys,
    auth,
    billing,
    chat,
    documents,
    health,
    org,
    public_api,
    sales,
    sessions,
    share,
    watches,
)
from apps.api.settings import Settings, get_settings

log = logging.getLogger("api")

STATUS_CODES = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed",
                409: "conflict", 413: "payload_too_large", 429: "rate_limited"}
STATUS_MESSAGES = {404: "Không tìm thấy.", 405: "Phương thức không được hỗ trợ.", 401: "Bạn cần đăng nhập.",
                   403: "Bạn không có quyền thực hiện thao tác này."}


def _init_sentry(settings: Settings) -> None:
    if not settings.SENTRY_DSN:
        return
    try:
        import sentry_sdk
    except ImportError:
        log.warning("SENTRY_DSN đã đặt nhưng chưa cài sentry-sdk")
        return
    sentry_sdk.init(dsn=settings.SENTRY_DSN, environment=settings.ENV, traces_sample_rate=0.05, send_default_pii=False)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    install_pii_filter()
    _init_sentry(settings)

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
        st.background = set()
        await st.rag.start()
        reload_task = asyncio.create_task(st.rag.listen_reload(st.redis))
        log.info("API sẵn sàng (ENV=%s)", settings.ENV)
        try:
            yield
        finally:
            reload_task.cancel()
            if st.background:
                await asyncio.wait(st.background, timeout=30)
            await st.redis.aclose()
            await st.rag.close()
            await st.db.close()

    docs = None if settings.is_prod else "/api/docs"
    app = FastAPI(title="Hỏi Luật API", version="1.0", lifespan=lifespan, docs_url=docs, redoc_url=None,
                  openapi_url=None if settings.is_prod else "/api/openapi.json")
    st = app.state
    st.settings = settings
    keys = KeyStore.load(settings.JWT_KEYS_DIR, generate_if_missing=settings.ENV in ("dev", "test"))
    st.keys = keys
    st.jwt = JWTService(keys, settings.JWT_ISSUER, settings.JWT_AUDIENCE, settings.ACCESS_TOKEN_TTL_SECONDS)
    st.email = make_email_sender(settings)
    st.rag = RagService(settings)

    # ---------------------------------------------------------------- lỗi theo hợp đồng
    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        return JSONResponse(exc.body(), status_code=exc.status, headers=exc.headers or None)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        details = [{"loc": list(e.get("loc", [])), "msg": e.get("msg", "")} for e in exc.errors()]
        return JSONResponse({"error": "validation_error", "message": "Dữ liệu gửi lên không hợp lệ.", "details": details},
                            status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        code = STATUS_CODES.get(exc.status_code, "error")
        msg = exc.detail if isinstance(exc.detail, str) and exc.status_code not in STATUS_MESSAGES else \
            STATUS_MESSAGES.get(exc.status_code, str(exc.detail))
        return JSONResponse({"error": code, "message": msg}, status_code=exc.status_code,
                            headers=getattr(exc, "headers", None))

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("lỗi không xử lý: %s %s", request.method, request.url.path)
        await count_error(getattr(request.app.state, "redis", None))
        return JSONResponse({"error": "internal_error", "message": "Đã có lỗi xảy ra. Vui lòng thử lại sau."},
                            status_code=500)

    # ---------------------------------------------------------------- routes
    prefix = "/api/v1"
    for r in (auth, account, sessions, chat, documents, watches, billing, org, api_keys, admin, public_api, share,
              sales):
        app.include_router(r.router, prefix=prefix)
    app.include_router(health.router)

    @app.get("/.well-known/jwks.json", include_in_schema=False)
    async def jwks():
        return JSONResponse(build_jwks(keys), headers={"Cache-Control": "public, max-age=300"})

    # ---------------------------------------------------------------- middleware (thứ tự: ngoài cùng thêm sau cùng)
    app.add_middleware(RateLimitHeaderMiddleware)
    app.add_middleware(ErrorCounterMiddleware)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=(settings.MAX_UPLOAD_MB + 1) * 1024 * 1024)
    app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True,
                       allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
                       allow_headers=["Authorization", "Content-Type"],
                       expose_headers=["Retry-After", "X-RateLimit-Limit", "X-RateLimit-Remaining",
                                       "X-RateLimit-Reset", "Content-Disposition"])

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        return resp

    return app


def __getattr__(name: str):
    # `uvicorn apps.api.main:app`: tạo app khi được truy cập lần đầu (import module không tốn tài nguyên).
    if name == "app":
        globals()["app"] = create_app()
        return globals()["app"]
    raise AttributeError(name)
