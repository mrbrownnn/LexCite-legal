"""PayOS (VietQR chuyển khoản ngân hàng) — gọi REST trực tiếp bằng httpx, không dùng SDK.

Tài liệu chính thức:
- API (tạo / lấy / hủy link thanh toán, webhook): https://payos.vn/docs/api/
- Kiểm tra chữ ký: https://payos.vn/docs/tich-hop-webhook/kiem-tra-du-lieu-voi-signature/

Chữ ký:
- Tạo link: HMAC-SHA256 (checksum key) trên
  "amount=$amount&cancelUrl=$cancelUrl&description=$description&orderCode=$orderCode&returnUrl=$returnUrl".
- Webhook (và `data` trong phản hồi API): sắp xếp key của `data` theo alphabet, nối "key=value" bằng "&";
  null/"null"/"undefined" -> chuỗi rỗng; mảng -> JSON (key của từng phần tử được sắp xếp). HMAC-SHA256, hex thường.

Webhook không có timestamp: chống phát lại bằng idempotency (payment_events + chuyển trạng thái đơn đúng một lần)
và đối chiếu orderCode, paymentLinkId, số tiền với đơn đã lưu (apps/api/routes/billing_vn.py).
PayOS chỉ cần mã HTTP 2xx để xác nhận đã nhận webhook.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging

import httpx

from apps.api.billing.gateways import CheckoutResult, GatewayError, OrderInfo, QueryResult

log = logging.getLogger(__name__)

PAYOS_API = "https://api-merchant.payos.vn"
# Trạng thái link thanh toán PayOS -> trạng thái đơn của ta (PENDING / PROCESSING / UNDERPAID: còn chờ).
STATUS_MAP = {"PAID": "paid", "CANCELLED": "canceled", "EXPIRED": "expired", "FAILED": "failed"}


class SignatureError(Exception):
    pass


def _hmac(data: str, key: str) -> str:
    return hmac.new(key.encode(), data.encode("utf-8"), hashlib.sha256).hexdigest()


def _value(v) -> str:
    if v is None or v in ("null", "undefined"):
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, list):
        items = [dict(sorted(e.items())) if isinstance(e, dict) else e for e in v]
        return json.dumps(items, ensure_ascii=False, separators=(",", ":"))
    if isinstance(v, dict):
        return json.dumps(dict(sorted(v.items())), ensure_ascii=False, separators=(",", ":"))
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def data_signature(data: dict, checksum_key: str) -> str:
    """Chữ ký của object `data` (webhook, phản hồi API) theo tài liệu "Kiểm tra dữ liệu với signature"."""
    return _hmac("&".join(f"{k}={_value(data[k])}" for k in sorted(data)), checksum_key)


def create_signature(*, amount: int, cancel_url: str, description: str, order_code: int, return_url: str,
                     checksum_key: str) -> str:
    return _hmac(f"amount={amount}&cancelUrl={cancel_url}&description={description}&orderCode={order_code}"
                 f"&returnUrl={return_url}", checksum_key)


def verify_webhook(body: dict, checksum_key: str) -> dict:
    """Trả về `data` nếu chữ ký đúng (so sánh thời gian hằng), ngược lại SignatureError."""
    if not checksum_key:
        raise SignatureError("chưa cấu hình PAYOS_CHECKSUM_KEY")
    if not isinstance(body, dict):
        raise SignatureError("payload không phải object")
    data, sig = body.get("data"), body.get("signature")
    if not isinstance(data, dict) or not isinstance(sig, str) or not sig:
        raise SignatureError("thiếu data/signature")
    if not hmac.compare_digest(data_signature(data, checksum_key), sig.lower()):
        raise SignatureError("chữ ký không khớp")
    return data


class PayOSGateway:
    name = "payos"

    def __init__(self, client_id: str, api_key: str, checksum_key: str, *, base_url: str = PAYOS_API,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.client_id, self.api_key, self.checksum_key = client_id, api_key, checksum_key
        self.base_url = base_url.rstrip("/")
        self.transport = transport

    async def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        headers = {"x-client-id": self.client_id, "x-api-key": self.api_key}
        try:
            async with httpx.AsyncClient(timeout=15, transport=self.transport) as client:
                r = await client.request(method, f"{self.base_url}{path}", json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise GatewayError(f"payos {path}: {exc.__class__.__name__}") from exc
        try:
            res = r.json()
        except ValueError as exc:
            raise GatewayError(f"payos {path}: HTTP {r.status_code}, không phải JSON") from exc
        if r.status_code >= 400 or res.get("code") != "00" or not isinstance(res.get("data"), dict):
            log.error("payos %s lỗi HTTP %s code=%s", path, r.status_code, res.get("code"))
            raise GatewayError(f"payos {path}: {res.get('code')} {res.get('desc')}")
        # Phản hồi cũng được ký bằng checksum key: từ chối dữ liệu bị sửa trên đường truyền.
        sig = res.get("signature")
        if sig and not hmac.compare_digest(data_signature(res["data"], self.checksum_key), str(sig).lower()):
            raise GatewayError(f"payos {path}: chữ ký phản hồi không khớp")
        return res["data"]

    async def create(self, order: OrderInfo) -> CheckoutResult:
        body = {"orderCode": order.order_code, "amount": order.amount_vnd, "description": order.description,
                "cancelUrl": order.cancel_url, "returnUrl": order.return_url, "expiredAt": order.expires_at_unix}
        body["signature"] = create_signature(amount=order.amount_vnd, cancel_url=order.cancel_url,
                                             description=order.description, order_code=order.order_code,
                                             return_url=order.return_url, checksum_key=self.checksum_key)
        b = order.buyer or {}
        for src, dst in (("name", "buyerName"), ("company_name", "buyerCompanyName"), ("tax_code", "buyerTaxCode"),
                         ("address", "buyerAddress"), ("email", "buyerEmail")):
            if b.get(src):
                body[dst] = b[src]
        data = await self._call("POST", "/v2/payment-requests", body)
        if int(data.get("amount", -1)) != order.amount_vnd or int(data.get("orderCode", -1)) != order.order_code:
            raise GatewayError("payos: phản hồi không khớp đơn")
        return CheckoutResult(checkout_url=data["checkoutUrl"], provider_ref=data.get("paymentLinkId"),
                              qr_code=data.get("qrCode"))

    async def query(self, order: OrderInfo) -> QueryResult:
        data = await self._call("GET", f"/v2/payment-requests/{order.order_code}")
        status = STATUS_MAP.get(str(data.get("status", "")).upper(), "pending")
        txns = data.get("transactions") or []
        ref = txns[-1].get("reference") if txns and isinstance(txns[-1], dict) else None
        paid = data.get("amountPaid")
        return QueryResult(status=status, amount_vnd=int(paid) if paid is not None else None,
                           provider_ref=data.get("id"), provider_txn=ref, raw=data)

    async def cancel(self, order_code: int, reason: str = "") -> None:
        await self._call("POST", f"/v2/payment-requests/{order_code}/cancel", {"cancellationReason": reason})
