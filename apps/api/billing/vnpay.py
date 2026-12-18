"""VNPay (cổng PAY 2.1.0) — tạo URL thanh toán chuyển hướng, xác minh IPN / Return URL, truy vấn querydr.

Tài liệu chính thức:
- Thanh toán PAY (URL thanh toán, IPN, Return URL, bảng mã lỗi):
  https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html
- Truy vấn / hoàn tiền (querydr, refund): https://sandbox.vnpayment.vn/apis/docs/truy-van-hoan-tien/querydr&refund.html
- Đăng ký tài khoản sandbox: https://pay.vnpaytest.vn/dev-registration

Chữ ký vnp_SecureHash: sắp xếp tham số vnp_* tăng dần theo tên, nối `urlencode(key)=urlencode(value)` bằng "&"
(urlencode kiểu PHP: khoảng trắng -> "+"), HMAC-SHA512 với vnp_HashSecret. Khi xác minh, bỏ vnp_SecureHash và
vnp_SecureHashType khỏi chuỗi. Số tiền gửi/nhận nhân 100.

IPN phải trả JSON {"RspCode": "..", "Message": ".."}: 00 = ghi nhận thành công, 02 = đơn đã xác nhận trước đó,
01 = không tìm thấy đơn, 04 = sai số tiền, 97 = sai chữ ký, 99 = lỗi khác. VNPay ngừng gọi lại với 00/02 và gọi lại
tối đa 10 lần, cách nhau 5 phút, với 01/04/97/99/timeout.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from datetime import UTC, datetime, timedelta, timezone
from urllib.parse import quote_plus

import httpx

from apps.api.billing.gateways import CheckoutResult, GatewayError, OrderInfo, QueryResult

log = logging.getLogger(__name__)

VERSION = "2.1.0"
VN_TZ = timezone(timedelta(hours=7))
# Bảng mã vnp_TransactionStatus (tài liệu PAY): 00 thành công, 01 chưa hoàn tất, 02 lỗi, 04 giao dịch đảo,
# 07 nghi ngờ gian lận. Chỉ 00 (kèm vnp_ResponseCode 00) mới kích hoạt gói; 01/04 còn chờ đối soát.
PENDING_TXN = {"01", "04"}


def _enc(s: str) -> str:
    # urlencode của PHP (code mẫu VNPay): như quote_plus nhưng mã hóa cả "~".
    return quote_plus(str(s), safe="").replace("~", "%7E")


def hash_data(params: dict[str, str]) -> str:
    return "&".join(f"{_enc(k)}={_enc(params[k])}" for k in sorted(params) if params[k] not in (None, ""))


def hmac512(secret: str, data: str) -> str:
    return hmac.new(secret.encode(), data.encode("utf-8"), hashlib.sha512).hexdigest()


def sign(params: dict[str, str], secret: str) -> str:
    return hmac512(secret, hash_data(params))


def vn_time(ts: datetime | float) -> str:
    dt = datetime.fromtimestamp(ts, UTC) if isinstance(ts, int | float) else ts
    return dt.astimezone(VN_TZ).strftime("%Y%m%d%H%M%S")


def build_payment_url(pay_url: str, params: dict[str, str], secret: str) -> str:
    query = hash_data(params)
    return f"{pay_url}?{query}&vnp_SecureHash={hmac512(secret, query)}"


class SignatureError(Exception):
    pass


def verify_params(params: dict[str, str], secret: str) -> dict[str, str]:
    """Xác minh tham số IPN / Return URL. Trả về các tham số vnp_* (không gồm chữ ký) nếu hợp lệ."""
    if not secret:
        raise SignatureError("chưa cấu hình VNPAY_HASH_SECRET")
    got = params.get("vnp_SecureHash") or ""
    data = {k: v for k, v in params.items() if k.startswith("vnp_") and k not in ("vnp_SecureHash", "vnp_SecureHashType")}
    if not got or not hmac.compare_digest(sign(data, secret), got.lower()):
        raise SignatureError("chữ ký không khớp")
    return data


def is_success(p: dict[str, str]) -> bool:
    return p.get("vnp_ResponseCode") == "00" and p.get("vnp_TransactionStatus") == "00"


def ipn_response(code: str, message: str) -> dict[str, str]:
    return {"RspCode": code, "Message": message}


class VNPayGateway:
    name = "vnpay"

    def __init__(self, tmn_code: str, hash_secret: str, *, pay_url: str, api_url: str,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.tmn_code, self.hash_secret = tmn_code, hash_secret
        self.pay_url, self.api_url = pay_url, api_url
        self.transport = transport

    def payment_params(self, order: OrderInfo) -> dict[str, str]:
        return {
            "vnp_Version": VERSION, "vnp_Command": "pay", "vnp_TmnCode": self.tmn_code,
            "vnp_Amount": str(order.amount_vnd * 100), "vnp_CreateDate": vn_time(order.created_at_unix),
            "vnp_CurrCode": "VND", "vnp_IpAddr": order.client_ip or "127.0.0.1",
            "vnp_Locale": "en" if order.locale == "en" else "vn",
            # Tiếng Việt không dấu, không ký tự đặc biệt (tài liệu PAY)
            "vnp_OrderInfo": f"Thanh toan don hang {order.order_code}", "vnp_OrderType": "other",
            "vnp_ReturnUrl": order.return_url, "vnp_ExpireDate": vn_time(order.expires_at_unix),
            "vnp_TxnRef": str(order.order_code),
        }

    async def create(self, order: OrderInfo) -> CheckoutResult:
        return CheckoutResult(checkout_url=build_payment_url(self.pay_url, self.payment_params(order),
                                                             self.hash_secret))

    def querydr_body(self, order: OrderInfo, *, request_id: str | None = None, now: datetime | None = None,
                     server_ip: str = "127.0.0.1") -> dict[str, str]:
        body = {"vnp_RequestId": request_id or secrets.token_hex(16), "vnp_Version": VERSION,
                "vnp_Command": "querydr", "vnp_TmnCode": self.tmn_code, "vnp_TxnRef": str(order.order_code),
                "vnp_OrderInfo": f"Truy van don hang {order.order_code}",
                "vnp_TransactionDate": vn_time(order.created_at_unix),
                "vnp_CreateDate": vn_time(now or datetime.now(UTC)), "vnp_IpAddr": server_ip}
        keys = ["vnp_RequestId", "vnp_Version", "vnp_Command", "vnp_TmnCode", "vnp_TxnRef", "vnp_TransactionDate",
                "vnp_CreateDate", "vnp_IpAddr", "vnp_OrderInfo"]
        body["vnp_SecureHash"] = hmac512(self.hash_secret, "|".join(body[k] for k in keys))
        return body

    def verify_querydr_response(self, res: dict) -> None:
        keys = ["vnp_ResponseId", "vnp_Command", "vnp_ResponseCode", "vnp_Message", "vnp_TmnCode", "vnp_TxnRef",
                "vnp_Amount", "vnp_BankCode", "vnp_PayDate", "vnp_TransactionNo", "vnp_TransactionType",
                "vnp_TransactionStatus", "vnp_OrderInfo", "vnp_PromotionCode", "vnp_PromotionAmount"]
        data = "|".join(str(res.get(k) or "") for k in keys)
        if not hmac.compare_digest(hmac512(self.hash_secret, data), str(res.get("vnp_SecureHash") or "").lower()):
            raise GatewayError("vnpay querydr: chữ ký phản hồi không khớp")

    async def query(self, order: OrderInfo) -> QueryResult:
        body = self.querydr_body(order)
        try:
            async with httpx.AsyncClient(timeout=15, transport=self.transport) as client:
                r = await client.post(self.api_url, json=body)
            res = r.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise GatewayError(f"vnpay querydr: {exc.__class__.__name__}") from exc
        code = str(res.get("vnp_ResponseCode", ""))
        if code == "91":            # không tìm thấy giao dịch: khách chưa vào trang thanh toán
            return QueryResult(status="pending", raw=res)
        if code != "00":
            raise GatewayError(f"vnpay querydr: vnp_ResponseCode={code}")
        self.verify_querydr_response(res)
        if res.get("vnp_TmnCode") != self.tmn_code or str(res.get("vnp_TxnRef")) != str(order.order_code):
            raise GatewayError("vnpay querydr: phản hồi không khớp đơn")
        txn = str(res.get("vnp_TransactionStatus", ""))
        status = "paid" if txn == "00" else "pending" if txn in PENDING_TXN else "failed"
        amount = int(res["vnp_Amount"]) // 100 if str(res.get("vnp_Amount", "")).isdigit() else None
        return QueryResult(status=status, amount_vnd=amount, provider_ref=str(res.get("vnp_TransactionNo") or "") or None,
                           provider_txn=res.get("vnp_BankCode"), raw=res)
