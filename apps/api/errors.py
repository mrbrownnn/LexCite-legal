"""Lỗi theo hợp đồng API: {"error": "<mã>", "message": "<tiếng Việt>", ...}."""
from __future__ import annotations

from typing import Any


class ApiError(Exception):
    def __init__(self, status: int, error: str, message: str, *, headers: dict[str, str] | None = None,
                 **extra: Any):
        super().__init__(message)
        self.status, self.error, self.message = status, error, message
        self.headers = headers or {}
        self.extra = extra

    def body(self) -> dict:
        return {"error": self.error, "message": self.message, **self.extra}


def unauthorized(msg: str = "Phiên đăng nhập không hợp lệ hoặc đã hết hạn. Vui lòng đăng nhập lại.") -> ApiError:
    return ApiError(401, "unauthorized", msg)


def forbidden(msg: str = "Bạn không có quyền thực hiện thao tác này.") -> ApiError:
    return ApiError(403, "forbidden", msg)


def not_found(msg: str = "Không tìm thấy.") -> ApiError:
    return ApiError(404, "not_found", msg)


def plan_required(feature: str, msg: str | None = None) -> ApiError:
    return ApiError(403, "plan_required", msg or "Tính năng này cần nâng cấp gói dịch vụ.", feature=feature)


def validation(msg: str, **extra) -> ApiError:
    return ApiError(422, "validation_error", msg, **extra)
