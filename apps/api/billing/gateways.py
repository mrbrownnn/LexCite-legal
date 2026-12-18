"""Trừu tượng cổng thanh toán trong nước (kỳ trả trước, VND số nguyên).

Mỗi cổng hiện thực `PaymentGateway`: tạo phiên thanh toán cho một đơn (`create`) và truy vấn trạng thái đơn
(`query`, dùng cho job đối soát và khi trang chờ thanh toán hỏi lại). Xác minh webhook/IPN là đặc thù từng cổng nên
nằm trong module của cổng đó (apps/api/billing/payos.py, vnpay.py); route chỉ gọi `orders.apply_paid` sau khi
chữ ký, mã đơn và số tiền đều khớp.

Stripe (thẻ quốc tế, tự gia hạn) vẫn đi đường riêng: apps/api/billing/webhooks.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

Status = Literal["pending", "paid", "failed", "canceled", "expired"]


@dataclass
class CheckoutResult:
    checkout_url: str
    provider_ref: str | None = None      # PayOS paymentLinkId
    qr_code: str | None = None           # chuỗi VietQR


@dataclass
class QueryResult:
    status: Status
    amount_vnd: int | None = None        # số tiền cổng ghi nhận đã thu
    provider_ref: str | None = None
    provider_txn: str | None = None
    raw: dict = field(default_factory=dict)


@dataclass
class OrderInfo:
    """Những gì cổng cần biết về một đơn."""
    order_code: int
    amount_vnd: int
    description: str
    return_url: str
    cancel_url: str
    expires_at_unix: int
    client_ip: str = "127.0.0.1"
    locale: str = "vi"
    created_at_unix: int = 0
    buyer: dict | None = None


class GatewayError(Exception):
    """Cổng trả lỗi hoặc không gọi được (route trả 502, job đối soát thử lại lần sau)."""


class PaymentGateway(Protocol):
    name: str

    async def create(self, order: OrderInfo) -> CheckoutResult: ...

    async def query(self, order: OrderInfo) -> QueryResult: ...


def configured_gateways(settings) -> dict[str, bool]:
    return {"payos": bool(settings.PAYOS_CLIENT_ID and settings.PAYOS_API_KEY and settings.PAYOS_CHECKSUM_KEY),
            "vnpay": bool(settings.VNPAY_TMN_CODE and settings.VNPAY_HASH_SECRET)}


def gateway_for(settings, method: str) -> str | None:
    """Cổng sẽ xử lý phương thức `method` (payos | vnpay): cổng thật nếu đã cấu hình; 'mock' khi chạy
    BILLING_PROVIDER=mock (dev/CI) mà chưa có khóa; None = phương thức không khả dụng."""
    if configured_gateways(settings).get(method):
        return method
    if settings.BILLING_PROVIDER == "mock":
        return "mock"
    return None


def make_gateway(settings, provider: str, *, transport=None) -> PaymentGateway:
    if provider == "payos":
        from apps.api.billing.payos import PayOSGateway

        return PayOSGateway(settings.PAYOS_CLIENT_ID, settings.PAYOS_API_KEY, settings.PAYOS_CHECKSUM_KEY,
                            base_url=settings.PAYOS_API_URL, transport=transport)
    if provider == "vnpay":
        from apps.api.billing.vnpay import VNPayGateway

        return VNPayGateway(settings.VNPAY_TMN_CODE, settings.VNPAY_HASH_SECRET, pay_url=settings.VNPAY_URL,
                            api_url=settings.VNPAY_API_URL, transport=transport)
    if provider == "mock":
        return MockGateway(settings.WEB_URL)
    raise ValueError(f"cổng không hỗ trợ: {provider}")


class MockGateway:
    """Cổng giả lập cho dev/CI: không gọi mạng. Trang /billing/pay/{order_code} hiện mã QR giả và nút
    "Giả lập đã thanh toán" (POST /billing/mock/orders/{code}/pay, chỉ bật khi BILLING_PROVIDER=mock)."""
    name = "mock"

    def __init__(self, web_url: str):
        self.web_url = web_url

    async def create(self, order: OrderInfo) -> CheckoutResult:
        qr = f"MOCK-VIETQR|{order.order_code}|{order.amount_vnd}|{order.description}"
        return CheckoutResult(checkout_url=f"{self.web_url}/billing/pay/{order.order_code}",
                              provider_ref=f"mock_{order.order_code}", qr_code=qr)

    async def query(self, order: OrderInfo) -> QueryResult:
        return QueryResult(status="pending")
