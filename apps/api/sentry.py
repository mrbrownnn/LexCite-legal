"""Báo lỗi lên Sentry, chỉ bật khi đặt SENTRY_DSN (docs/operations.md mục 6.2).

Không gửi PII: send_default_pii=False (không cookie, IP, người dùng), không gửi thân request (câu hỏi pháp lý,
mật khẩu), bỏ query string và header nhạy cảm, che email/SĐT/CCCD trong message và breadcrumb.
"""
from __future__ import annotations

import logging
from typing import Any

from apps.api.pii import mask_pii

log = logging.getLogger("api")

DROP_HEADERS = {"authorization", "cookie", "set-cookie", "x-api-key", "x-forwarded-for", "x-real-ip",
                "cf-connecting-ip", "true-client-ip"}


def _scrub_request(req: dict[str, Any]) -> None:
    for key in ("data", "cookies", "query_string", "env"):
        req.pop(key, None)
    headers = req.get("headers")
    if isinstance(headers, dict):
        req["headers"] = {k: v for k, v in headers.items() if k.lower() not in DROP_HEADERS}


def scrub_event(event: dict[str, Any], _hint: dict[str, Any] | None = None) -> dict[str, Any]:
    """before_send / before_send_transaction: bỏ thân request và mọi trường có thể chứa dữ liệu cá nhân."""
    if isinstance(event.get("request"), dict):
        _scrub_request(event["request"])
    event.pop("user", None)
    if isinstance(event.get("message"), str):
        event["message"] = mask_pii(event["message"])
    logentry = event.get("logentry")
    if isinstance(logentry, dict):
        for k in ("message", "formatted"):
            if isinstance(logentry.get(k), str):
                logentry[k] = mask_pii(logentry[k])
        logentry.pop("params", None)
    for exc in (event.get("exception") or {}).get("values") or []:
        if isinstance(exc.get("value"), str):
            exc["value"] = mask_pii(exc["value"])
        # Biến cục bộ trong stack frame có thể chứa câu hỏi, token: không gửi.
        for frame in (exc.get("stacktrace") or {}).get("frames") or []:
            frame.pop("vars", None)
    crumbs = event.get("breadcrumbs")
    values = crumbs.get("values") if isinstance(crumbs, dict) else crumbs
    for crumb in values or []:
        if isinstance(crumb.get("message"), str):
            crumb["message"] = mask_pii(crumb["message"])
        crumb.pop("data", None)
    return event


def init_sentry(settings) -> bool:
    """Khởi tạo Sentry nếu có DSN; trả về True khi đã bật."""
    if not settings.SENTRY_DSN:
        return False
    try:
        import sentry_sdk
    except ImportError:
        log.warning("SENTRY_DSN đã đặt nhưng chưa cài sentry-sdk")
        return False
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.SENTRY_ENVIRONMENT or settings.ENV,
        release=settings.SENTRY_RELEASE or None,
        traces_sample_rate=settings.SENTRY_TRACES_SAMPLE_RATE,
        send_default_pii=False,
        include_local_variables=False,
        max_request_body_size="never",
        before_send=scrub_event,
        before_send_transaction=scrub_event,
    )
    return True
