"""Lỗi theo hợp đồng API: {"error": "<mã>", "message": "<thông báo theo ngôn ngữ>", ...}.

`error` là mã ổn định (client dựa vào đây). `message` là key bản dịch (err.*) với tham số `params`; bộ xử lý lỗi
trong main.py dịch theo Accept-Language / ngôn ngữ của người dùng. Chuỗi không phải key được trả nguyên văn.
"""
from __future__ import annotations

from typing import Any

from apps.api.i18n import catalog


class ApiError(Exception):
    def __init__(self, status: int, error: str, message: str, *, params: dict[str, Any] | None = None,
                 headers: dict[str, str] | None = None, **extra: Any):
        self.status, self.error, self.key = status, error, message
        self.params = params or {}
        self.headers = headers or {}
        self.extra = extra
        super().__init__(self.localized())

    @property
    def message(self) -> str:
        return self.localized()

    def localized(self, locale: str | None = None) -> str:
        return catalog.tr(self.key, locale, **self.params) if catalog.has(self.key) else self.key

    def body(self, locale: str | None = None) -> dict:
        return {"error": self.error, "message": self.localized(locale), **self.extra}


def unauthorized(msg: str = "err.unauthorized") -> ApiError:
    return ApiError(401, "unauthorized", msg)


def forbidden(msg: str = "err.forbidden") -> ApiError:
    return ApiError(403, "forbidden", msg)


def not_found(msg: str = "err.notFound") -> ApiError:
    return ApiError(404, "not_found", msg)


def plan_required(feature: str, msg: str | None = None, **params) -> ApiError:
    return ApiError(403, "plan_required", msg or "err.planRequired", params=params, feature=feature)


def validation(msg: str, *, params: dict[str, Any] | None = None, **extra) -> ApiError:
    return ApiError(422, "validation_error", msg, params=params, **extra)
