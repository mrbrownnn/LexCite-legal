"""Chữ ký PayOS / VNPay theo ví dụ trong tài liệu chính thức, MST, cộng tháng, tách VAT, gói hiệu lực (không cần DB)."""
from __future__ import annotations

import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl, urlsplit

import pytest

from apps.api.billing import mst
from apps.api.billing.gateways import OrderInfo
from apps.api.billing.orders import add_months, split_vat
from apps.api.billing.payos import SignatureError, create_signature, data_signature, verify_webhook
from apps.api.billing.plans import effective_plan
from apps.api.billing.vnpay import SignatureError as VNPaySignatureError
from apps.api.billing.vnpay import VNPayGateway, hash_data, hmac512, is_success, sign, verify_params

# https://payos.vn/docs/tich-hop-webhook/kiem-tra-du-lieu-voi-signature/ — dữ liệu và chữ ký mẫu nguyên văn.
PAYOS_DOC_KEY = "1a54716c8f0efb2744fb28b6e38b25da7f67a925d98bc1c18bd8faaecadd7675"
PAYOS_DOC_WEBHOOK = {
    "code": "00", "desc": "success", "success": True,
    "data": {"orderCode": 123, "amount": 3000, "description": "VQRIO123", "accountNumber": "12345678",
             "reference": "TF230204212323", "transactionDateTime": "2023-02-04 18:25:00", "currency": "VND",
             "paymentLinkId": "124c33293c43417ab7879e14c8d9eb18", "code": "00", "desc": "Thành công",
             "counterAccountBankId": "", "counterAccountBankName": "", "counterAccountName": "",
             "counterAccountNumber": "", "virtualAccountName": "", "virtualAccountNumber": ""},
    "signature": "412e915d2871504ed31be63c8f62a149a4410d34c4c42affc9006ef9917eaa03",
}


def test_payos_webhook_signature_matches_doc_example():
    assert data_signature(PAYOS_DOC_WEBHOOK["data"], PAYOS_DOC_KEY) == PAYOS_DOC_WEBHOOK["signature"]
    assert verify_webhook(PAYOS_DOC_WEBHOOK, PAYOS_DOC_KEY)["orderCode"] == 123


@pytest.mark.parametrize("mutate", [
    lambda b: b["data"].__setitem__("amount", 300000),
    lambda b: b["data"].__setitem__("orderCode", 124),
    lambda b: b.__setitem__("signature", "0" * 64),
    lambda b: b.pop("signature"),
])
def test_payos_webhook_rejects_tampering(mutate):
    import copy

    body = copy.deepcopy(PAYOS_DOC_WEBHOOK)
    mutate(body)
    with pytest.raises(SignatureError):
        verify_webhook(body, PAYOS_DOC_KEY)
    with pytest.raises(SignatureError):
        verify_webhook(PAYOS_DOC_WEBHOOK, "")


def test_payos_null_and_array_formatting():
    # null -> "", mảng -> JSON với key phần tử đã sắp xếp (tài liệu: code mẫu JS/PHP/Python)
    data = {"b": None, "a": [{"y": 1, "x": "Đ"}], "c": "null"}
    expected = hmac.new(b"k", 'a=[{"x":"Đ","y":1}]&b=&c='.encode(), hashlib.sha256).hexdigest()
    assert data_signature(data, "k") == expected


def test_payos_create_signature_string_order():
    # https://payos.vn/docs/api/ : amount=$amount&cancelUrl=$cancelUrl&description=$description&orderCode=$orderCode&returnUrl=$returnUrl
    s = "amount=2000&cancelUrl=https://a.vn/c&description=HL100001&orderCode=100001&returnUrl=https://a.vn/r"
    assert create_signature(amount=2000, cancel_url="https://a.vn/c", description="HL100001", order_code=100001,
                            return_url="https://a.vn/r", checksum_key="k") == \
        hmac.new(b"k", s.encode(), hashlib.sha256).hexdigest()


# https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html — URL thanh toán mẫu (chuỗi dữ liệu ký = query).
VNPAY_DOC_PAY_URL = (
    "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html?vnp_Amount=1806000&vnp_Command=pay&vnp_CreateDate=20210801153333"
    "&vnp_CurrCode=VND&vnp_IpAddr=127.0.0.1&vnp_Locale=vn&vnp_OrderInfo=Thanh+toan+don+hang+%3A5&vnp_OrderType=other"
    "&vnp_ReturnUrl=https%3A%2F%2Fdomainmerchant.vn%2FReturnUrl&vnp_TmnCode=DEMOV210&vnp_TxnRef=5&vnp_Version=2.1.0"
    "&vnp_SecureHash=3e0d61a0c0534b2e36680b3f7277743e8784cc4e1d68fa7d276e79c23be7d6318d338b477910a27992f5057bb1582bd4"
    "4bd82ae8009ffaf6d141219218625c42")
# IPN mẫu trong cùng trang.
VNPAY_DOC_IPN = (
    "vnp_Amount=1000000&vnp_BankCode=NCB&vnp_BankTranNo=VNP14226112&vnp_CardType=ATM&vnp_OrderInfo=Thanh+toan+don+hang"
    "+thoi+gian%3A+2023-12-07+17%3A00%3A44&vnp_PayDate=20231207170112&vnp_ResponseCode=00&vnp_TmnCode=CTTVNP01"
    "&vnp_TransactionNo=14226112&vnp_TransactionStatus=00&vnp_TxnRef=166117")


def test_vnpay_hash_data_matches_doc_query_strings():
    """Bí mật của ví dụ không được công bố: kiểm tra chuỗi dữ liệu ký (sắp xếp + urlencode kiểu PHP) trùng từng byte
    với query trong ví dụ; HMAC-SHA512 trên chuỗi đó là phép tính chuẩn."""
    query = urlsplit(VNPAY_DOC_PAY_URL).query
    signed_part = query.rsplit("&vnp_SecureHash=", 1)[0]
    params = dict(parse_qsl(signed_part))
    assert hash_data(params) == signed_part
    assert hash_data(dict(parse_qsl(VNPAY_DOC_IPN))) == VNPAY_DOC_IPN


def test_vnpay_sign_verify_roundtrip_and_tamper():
    params = dict(parse_qsl(VNPAY_DOC_IPN))
    secret = "SECRETKEYSANDBOX"
    params["vnp_SecureHash"] = sign(params, secret)
    params["vnp_SecureHashType"] = "HmacSHA512"
    assert params["vnp_SecureHash"] == hmac512(secret, VNPAY_DOC_IPN)
    assert verify_params(params, secret)["vnp_TxnRef"] == "166117"
    assert is_success(params)
    for k, v in (("vnp_Amount", "100000000"), ("vnp_ResponseCode", "24"), ("vnp_TxnRef", "166118")):
        bad = dict(params, **{k: v})
        with pytest.raises(VNPaySignatureError):
            verify_params(bad, secret)
    with pytest.raises(VNPaySignatureError):
        verify_params(params, "other")


def test_vnpay_payment_url_and_querydr_checksum():
    gw = VNPayGateway("TMNCODE1", "SECRET", pay_url="https://sandbox.vnpayment.vn/paymentv2/vpcpay.html",
                      api_url="https://sandbox.vnpayment.vn/merchant_webapi/api/transaction")
    created = int(datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC).timestamp())
    order = OrderInfo(order_code=100123, amount_vnd=149000, description="HL100123", return_url="https://w.vn/r",
                      cancel_url="https://w.vn/r", expires_at_unix=created + 900, created_at_unix=created)
    p = gw.payment_params(order)
    assert p["vnp_Amount"] == "14900000" and p["vnp_CreateDate"] == "20260102100405"  # GMT+7
    assert p["vnp_ExpireDate"] == "20260102101905" and p["vnp_TxnRef"] == "100123"
    body = gw.querydr_body(order, request_id="r1", now=datetime(2026, 1, 2, 4, 0, tzinfo=UTC), server_ip="10.0.0.1")
    data = "r1|2.1.0|querydr|TMNCODE1|100123|20260102100405|20260102110000|10.0.0.1|Truy van don hang 100123"
    assert body["vnp_SecureHash"] == hmac512("SECRET", data)


@pytest.mark.parametrize("code,ok", [
    ("0100109106", True), ("0101243150", True), ("0100109107", False), ("010010910", False),
    ("0100109106-001", True), ("0100109106-000", False), ("0100109107-001", False),
    ("001099012345", True), ("01001091A6", False), ("", False), (" 0100 109 106 ", True),
])
def test_tax_code_validation(code, ok):
    assert mst.is_valid(code) is ok


def test_add_months_clamps_end_of_month():
    assert add_months(datetime(2026, 1, 31, 10, tzinfo=UTC), 1) == datetime(2026, 2, 28, 10, tzinfo=UTC)
    assert add_months(datetime(2026, 11, 15, tzinfo=UTC), 3) == datetime(2027, 2, 15, tzinfo=UTC)
    assert add_months(datetime(2028, 2, 29, tzinfo=UTC), 12) == datetime(2029, 2, 28, tzinfo=UTC)


def test_split_vat():
    assert split_vat(149000, "KCT") == (149000, 0)
    assert split_vat(110000, "10") == (100000, 10000)
    sub, vat = split_vat(399000, "8")
    assert sub + vat == 399000 and sub == 369444


def test_effective_plan_prepaid_grace():
    now = datetime.now(UTC)
    sub = {"plan_id": "pro", "status": "active", "provider": "payos", "current_period_end": now - timedelta(days=1),
           "grace_until": now + timedelta(days=2)}
    assert effective_plan(sub, now) == "pro"          # trong ân hạn
    assert effective_plan(sub | {"grace_until": now - timedelta(seconds=1)}, now) == "free"
    assert effective_plan(sub | {"provider": "vnpay", "status": "past_due", "grace_until": now - timedelta(1)}, now) == "free"


def _mock_invoice(buyer: dict) -> dict:
    return {"locale": "vi", "months": 1, "plan_name": "Pro", "invoice_number": "INV-1", "lookup_code": "LK1",
            "reference_code": "REF1", "total_vnd": 100000, "buyer": buyer}


def test_render_mock_invoice_escapes_buyer_fields():
    """Trường người mua do người dùng nhập được thoát trước khi vào reportlab Paragraph: ký tự markup không làm
    vỡ parser (ValueError -> 500) và không chèn được định dạng vào PDF."""
    from apps.api.routes.billing_vn import render_mock_invoice

    clean = render_mock_invoice(_mock_invoice({"company_name": "Acme Co", "name": "A", "tax_code": "0101"}))
    assert clean.startswith(b"%PDF-")

    # "<B>", "<font ...>" và "<" lẻ: trước khi sửa, reportlab ném ValueError khi build.
    for buyer in ({"company_name": "Acme <B>Corp", "tax_code": "0101"},
                  {"name": "a<b", "tax_code": "0101"},
                  {"company_name": "<font color=\"red\">x</font>", "tax_code": "0101"}):
        out = render_mock_invoice(_mock_invoice(buyer))
        assert out.startswith(b"%PDF-")
