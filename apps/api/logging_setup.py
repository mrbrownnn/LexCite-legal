"""Log có cấu trúc (JSON một dòng) bằng stdlib logging, không thêm thư viện.

Mỗi dòng có: ts, level, logger, msg, trace_id / span_id (OpenTelemetry), và ngữ cảnh yêu cầu (route, method,
status, org = hash của org_id — không ghi org_id/user_id thô). Thông điệp và traceback đi qua apps/api/pii.mask_pii.

LOG_FORMAT=json (mặc định ở staging/prod) | text (mặc định ở dev/test).
"""
from __future__ import annotations

import hashlib
import json
import logging
import sys
from contextvars import ContextVar, Token
from datetime import UTC, datetime

from apps.api.pii import PIIFilter, mask_pii

_ctx: ContextVar[dict | None] = ContextVar("log_context", default=None)

# Thuộc tính chuẩn của LogRecord: không đưa vào phần "extra" của JSON.
_STD = set(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {"message", "asctime", "taskName"}
_EXTRA_ALLOWED = {"route", "status", "duration_ms", "http_method", "org_id", "job", "event", "stage", "model",
                  "status_code", "reason"}


def org_hash(org_id) -> str | None:
    if not org_id:
        return None
    return hashlib.sha256(str(org_id).encode()).hexdigest()[:12]


def bind_log_context(**kw) -> Token:
    cur = dict(_ctx.get() or {})
    cur.update({k: v for k, v in kw.items() if v is not None})
    return _ctx.set(cur)


def reset_log_context(token: Token) -> None:
    try:
        _ctx.reset(token)
    except ValueError:  # token từ context khác (task con): bỏ qua
        pass


def bind_org(org_id) -> None:
    """Gắn org (đã hash) vào ngữ cảnh log của yêu cầu hiện tại (gọi trong dependency xác thực)."""
    cur = dict(_ctx.get() or {})
    cur["org"] = org_hash(org_id)
    _ctx.set(cur)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        from opentelemetry import trace

        out: dict = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": mask_pii(record.getMessage()),
        }
        ctx = _ctx.get() or {}
        out.update({k: v for k, v in ctx.items() if k != "trace_id"})
        sc = trace.get_current_span().get_span_context()
        if sc and sc.trace_id:
            out["trace_id"] = format(sc.trace_id, "032x")
            out["span_id"] = format(sc.span_id, "016x")
        elif ctx.get("trace_id"):
            out["trace_id"] = ctx["trace_id"]
        for k, v in record.__dict__.items():
            if k in _STD or k not in _EXTRA_ALLOWED:
                continue
            if k == "org_id":
                out["org"] = org_hash(v)
                continue
            out[k] = mask_pii(v) if isinstance(v, str) else v
        if record.exc_info:
            out["exc"] = mask_pii(self.formatException(record.exc_info))
        return json.dumps(out, ensure_ascii=False, default=str)


def configure_logging(fmt: str = "text", level: str = "INFO") -> None:
    """Gắn PIIFilter cho mọi handler; với fmt=json đặt JsonFormatter cho handler ghi ra stdout/stderr."""
    root = logging.getLogger()
    if not root.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
        root.setLevel(level)
    loggers = [root] + [logging.getLogger(n) for n in ("uvicorn", "uvicorn.access", "uvicorn.error")]
    for lg in loggers:
        for h in lg.handlers:
            if not any(isinstance(f, PIIFilter) for f in h.filters):
                h.addFilter(PIIFilter())
            if fmt == "json" and type(h) is logging.StreamHandler:
                h.setFormatter(JsonFormatter())
    if fmt == "json":
        # Log truy cập đã do ObservabilityMiddleware ghi (có route template, trace_id): tắt bản của uvicorn.
        logging.getLogger("uvicorn.access").disabled = True
