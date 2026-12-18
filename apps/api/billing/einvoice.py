"""Hóa đơn điện tử (Nghị định 123/2020/NĐ-CP): trừu tượng nhà cung cấp + SePay eInvoice + mock, và job phát hành.

Vì sao SePay eInvoice: tài liệu REST công khai, đầy đủ, có môi trường sandbox cách ly; ký số và gửi CQT qua nhà cung
cấp hóa đơn đã liên kết trong tài khoản SePay. (Cổng tài liệu MISA meInvoice chặn truy cập từ ngoài — HTTP 451;
đặc tả Viettel S-Invoice chỉ phát hành dạng tài liệu gửi riêng; VNPT dùng SOAP với WSDL riêng từng khách hàng.)

Tài liệu SePay eInvoice API v1 (https://developer.sepay.vn/vi/einvoice-api/v1/tong-quan):
- Token: POST /v1/token, Basic auth client_id:client_secret, hiệu lực 24 giờ — .../v1/tao-token
- Tài khoản nhà cung cấp (mẫu số, ký hiệu): GET /v1/provider-accounts/{id} — .../v1/chi-tiet-tai-khoan
- Xuất hóa đơn: POST /v1/invoices/create (is_draft=false: xuất và phát hành luôn) — .../v1/xuat-hoa-don-dien-tu
- Theo dõi: GET /v1/invoices/create/check/{tracking_code} — .../v1/theo-doi-trang-thai-xuat-hoa-don
- Chi tiết: GET /v1/invoices/{reference_code} — .../v1/chi-tiet-hoa-don
- Xử lý lỗi / lịch retry: .../v1/xu-ly-loi
Base URL: sandbox https://einvoice-api-sandbox.sepay.vn, production https://einvoice-api.sepay.vn.

Job `process_invoices` (idempotent, an toàn khi chạy song song):
- Giành quyền xử lý từng hóa đơn bằng "lease" (dời next_attempt_at) trong transaction ngắn, gọi API ngoài transaction.
- reference_code cố định "HL<order_code>": gửi lại sau sự cố mạng -> SePay trả 409 EINVOICE_DOCUMENT_EXISTED,
  ta chuyển sang tra cứu chi tiết thay vì xuất trùng.
- Lỗi tạm thời: thử lại với backoff mũ (tối đa EINVOICE_MAX_ATTEMPTS lần); lỗi dữ liệu/tài khoản: 'failed' để xử lý tay.
- Phát hành xong: lưu số hóa đơn, mã tra cứu, link PDF và email cho người mua (một lần — emailed_at).
"""
from __future__ import annotations

import base64
import logging
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone

import httpx

from apps.api.i18n import tr

log = logging.getLogger(__name__)

VN_TZ = timezone(timedelta(hours=7))
LEASE = timedelta(minutes=5)
# Mã thuế suất SePay cho items[].tax_rate: -2 không chịu thuế, -1 không kê khai tính nộp thuế, 0/5/8/10 (%).
SEPAY_TAX_RATE = {"KCT": -2, "KKKNT": -1, "0": 0, "5": 5, "8": 8, "10": 10}


class TransientError(Exception):
    """Lỗi tạm thời (mạng, 5xx không mã, token hết hạn): thử lại sau."""


class PermanentError(Exception):
    """Lỗi dữ liệu / trạng thái tài khoản: gọi lại không đổi kết quả -> 'failed', cần xử lý tay."""


@dataclass
class Issued:
    invoice_number: str | None
    lookup_code: str | None
    pdf_url: str | None


@dataclass
class CheckResult:
    status: str                         # pending | issued | failed
    issued: Issued | None = None
    message: str = ""
    retry_at: datetime | None = None
    raw: dict = field(default_factory=dict)


class EInvoiceProvider:
    name = "base"

    async def create(self, inv: dict) -> str:
        """Gửi yêu cầu xuất hóa đơn; trả tracking_code (hoặc '' nếu đã tồn tại -> gọi lookup)."""
        raise NotImplementedError

    async def check(self, inv: dict) -> CheckResult:
        raise NotImplementedError


class MockEInvoiceProvider(EInvoiceProvider):
    """Dev/CI: phát hành ngay, số hóa đơn giả, PDF do API tự sinh (link ký HMAC)."""
    name = "mock"

    def __init__(self, pdf_url_for=None, fail_times: int = 0):
        self.pdf_url_for = pdf_url_for
        self.fail_times = fail_times     # test: số lần đầu ném TransientError
        self.created: list[str] = []

    async def create(self, inv: dict) -> str:
        if self.fail_times > 0:
            self.fail_times -= 1
            raise TransientError("mock: lỗi tạm thời")
        if inv["reference_code"] in self.created:
            return ""
        self.created.append(inv["reference_code"])
        return f"mock-{inv['reference_code']}"

    async def check(self, inv: dict) -> CheckResult:
        num = str(int(inv["reference_code"].removeprefix("HL")) % 10_000_000).zfill(7)
        pdf = self.pdf_url_for(inv) if self.pdf_url_for else None
        return CheckResult("issued", Issued(num, f"MOCK-{inv['reference_code']}", pdf))


class SePayEInvoiceProvider(EInvoiceProvider):
    name = "sepay"

    def __init__(self, *, base_url: str, client_id: str, client_secret: str, provider_account_id: str,
                 template_code: str = "", invoice_series: str = "",
                 transport: httpx.AsyncBaseTransport | None = None):
        self.base_url = base_url.rstrip("/")
        self.client_id, self.client_secret = client_id, client_secret
        self.account_id = provider_account_id
        self.template_code, self.invoice_series = template_code, invoice_series
        self.transport = transport
        self._token: tuple[str, float] | None = None

    async def _token_value(self) -> str:
        if self._token and self._token[1] > time.time() + 60:
            return self._token[0]
        basic = base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
        res = await self._raw("POST", "/v1/token", headers={"Authorization": f"Basic {basic}"})
        data = res.get("data") or {}
        self._token = (data["access_token"], time.time() + int(data.get("expires_in", 86400)))
        return self._token[0]

    async def _raw(self, method: str, path: str, *, headers=None, json=None, ok_404=False) -> dict:
        try:
            async with httpx.AsyncClient(timeout=20, transport=self.transport) as c:
                r = await c.request(method, f"{self.base_url}{path}", headers=headers, json=json)
        except httpx.HTTPError as exc:
            raise TransientError(f"sepay {path}: {exc.__class__.__name__}") from exc
        try:
            body = r.json()
        except ValueError:
            body = {}
        if r.status_code < 400 and body.get("success", True) is not False:
            return body
        code = ((body.get("error") or {}).get("code") or "") if isinstance(body, dict) else ""
        if r.status_code == 409 and code == "EINVOICE_DOCUMENT_EXISTED":
            return {"existed": True}
        if r.status_code == 404 and ok_404:
            return {"not_found": True}
        if r.status_code == 401 or code == "TOKEN_EXPIRED":
            self._token = None
            raise TransientError(f"sepay {path}: token")
        if r.status_code >= 500 and code in ("", "INTERNAL_SERVER_ERROR"):
            raise TransientError(f"sepay {path}: HTTP {r.status_code}")
        # 400/422 và 500 kèm mã trạng thái tài khoản (QUOTA_HAS_BEEN_USERD_UP, BILLING_IS_UNPAID...): không tự hết.
        raise PermanentError(f"sepay {path}: HTTP {r.status_code} {code}")

    async def _call(self, method: str, path: str, **kw) -> dict:
        token = await self._token_value()
        return await self._raw(method, path, headers={"Authorization": f"Bearer {token}"}, **kw)

    async def _template(self) -> tuple[str, str]:
        if self.template_code and self.invoice_series:
            return self.template_code, self.invoice_series
        acc = (await self._call("GET", f"/v1/provider-accounts/{self.account_id}")).get("data") or {}
        # Ký hiệu chứa năm (C{YY}): luôn lấy từ API, không viết cứng. Ưu tiên mẫu 1 (hóa đơn GTGT).
        yy = datetime.now(VN_TZ).strftime("%y")
        templates = [t for t in acc.get("templates") or [] if f"C{yy}" in str(t.get("invoice_series", ""))]
        if self.template_code:
            templates = [t for t in templates if str(t.get("template_code")) == self.template_code] or templates
        if not templates:
            raise PermanentError("sepay: tài khoản không có mẫu/ký hiệu hóa đơn cho năm hiện tại")
        t = min(templates, key=lambda t: str(t.get("template_code")))
        return str(t["template_code"]), str(t["invoice_series"])

    def payload(self, inv: dict, template_code: str, series: str) -> dict:
        b = inv["buyer"] or {}
        company = b.get("type") == "company"
        buyer = {"type": "company" if company else "personal", "name": b.get("name") or b.get("company_name") or "",
                 "email": b.get("email") or None, "address": b.get("address") or None}
        if company:
            buyer |= {"legal_name": b.get("company_name"), "tax_code": b.get("tax_code")}
        elif b.get("tax_code"):
            buyer["tax_code"] = b["tax_code"]
        item = {"line_number": 1, "line_type": 1, "item_code": f"{inv['plan_id']}-{inv['months']}m".upper(),
                "item_name": tr("einvoice.itemName", "vi", plan=inv["plan_name"], months=inv["months"]),
                "unit": tr("einvoice.unit", "vi"), "quantity": 1, "unit_price": int(inv["subtotal_vnd"]),
                "tax_rate": SEPAY_TAX_RATE.get(inv["vat_rate"], -2), "tax_amount": int(inv["vat_vnd"])}
        return {"template_code": template_code, "invoice_series": series,
                "issued_date": datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S"), "currency": "VND",
                "provider_account_id": self.account_id, "reference_code": inv["reference_code"],
                "payment_method": "CK", "is_draft": False, "buyer": {k: v for k, v in buyer.items() if v},
                "items": [item], "total_amount": int(inv["total_vnd"])}

    async def create(self, inv: dict) -> str:
        template_code, series = await self._template()
        res = await self._call("POST", "/v1/invoices/create", json=self.payload(inv, template_code, series))
        if res.get("existed"):
            return ""
        return str((res.get("data") or {}).get("tracking_code") or "")

    async def check(self, inv: dict) -> CheckResult:
        if inv.get("tracking_code"):
            res = await self._call("GET", f"/v1/invoices/create/check/{inv['tracking_code']}")
            data = res.get("data") or {}
            status = str(data.get("status", ""))
            if status == "Success":
                return CheckResult("issued", self._issued(data.get("invoice") or {}, inv), raw=data)
            if status == "Failed":
                return CheckResult("failed", message=str(data.get("message") or ""), raw=data)
            retry = (data.get("retry") or {}).get("next_retry_at")
            try:
                retry_at = datetime.fromisoformat(str(retry)) if retry else None
            except ValueError:
                retry_at = None
            return CheckResult("pending", retry_at=retry_at, raw=data)
        # Không có tracking_code (409 đã tồn tại): tra cứu thẳng theo reference_code.
        res = await self._call("GET", f"/v1/invoices/{inv['reference_code']}", ok_404=True)
        if res.get("not_found"):
            return CheckResult("pending")
        data = res.get("data") or {}
        if data.get("status") == "issued":
            return CheckResult("issued", self._issued(data, inv), raw=data)
        return CheckResult("pending", raw=data)

    @staticmethod
    def _issued(d: dict, inv: dict) -> Issued:
        num = str(d.get("invoice_number") or "") or None
        # SePay tra cứu theo reference_code (mã tham chiếu) — dùng làm mã tra cứu hiển thị cho khách.
        return Issued(None if num == "0" else num, d.get("reference_code") or inv["reference_code"], d.get("pdf_url"))


def make_einvoice_provider(settings, *, transport=None, pdf_url_for=None) -> EInvoiceProvider | None:
    if settings.EINVOICE_PROVIDER == "sepay":
        return SePayEInvoiceProvider(base_url=settings.SEPAY_EINVOICE_URL, client_id=settings.SEPAY_EINVOICE_CLIENT_ID,
                                     client_secret=settings.SEPAY_EINVOICE_CLIENT_SECRET,
                                     provider_account_id=settings.SEPAY_EINVOICE_PROVIDER_ACCOUNT_ID,
                                     template_code=settings.SEPAY_EINVOICE_TEMPLATE_CODE,
                                     invoice_series=settings.SEPAY_EINVOICE_SERIES,
                                     transport=transport)
    if settings.EINVOICE_PROVIDER == "mock":
        return MockEInvoiceProvider(pdf_url_for=pdf_url_for)
    return None


def backoff(attempts: int) -> timedelta:
    return timedelta(minutes=min(2 ** max(attempts - 1, 0), 360))


def mock_pdf_url(settings, signer):
    def build(inv: dict) -> str:
        token = signer.sign("invoice-pdf", str(inv["id"]))
        return f"{settings.API_URL}/api/v1/billing/invoices/pdf?token={token}"
    return build


INV_SQL = ("SELECT i.*, o.plan_id, o.months, o.order_code, o.locale, p.name AS plan_name FROM invoices i "
           "JOIN payment_orders o ON o.id = i.order_id JOIN plans p ON p.id = o.plan_id")


async def _claim(db, invoice_id=None, limit: int = 20) -> list[dict]:
    async with db.system_tx() as conn:
        rows = await conn.fetch(
            "UPDATE invoices SET next_attempt_at = now() + $1::interval, updated_at = now() WHERE id IN ("
            "SELECT id FROM invoices WHERE status IN ('pending', 'processing') AND next_attempt_at <= now() "
            "AND ($2::uuid IS NULL OR id = $2) ORDER BY next_attempt_at LIMIT $3 FOR UPDATE SKIP LOCKED) RETURNING id",
            LEASE, invoice_id, limit)
        if not rows:
            return []
        full = await conn.fetch(INV_SQL + " WHERE i.id = ANY($1::uuid[])", [r["id"] for r in rows])
    return [dict(r) for r in full]


async def _email_buyer(conn, email_sender, inv: dict, issued: Issued, web_url: str) -> None:
    to = (inv["buyer"] or {}).get("email")
    if not to or email_sender is None:
        return
    loc = inv.get("locale") or "vi"
    link = issued.pdf_url or f"{web_url}/account/billing"
    await email_sender.send(to, tr("email.invoice.subject", loc, number=issued.invoice_number or inv["reference_code"]),
                            tr("email.invoice.body", loc, number=issued.invoice_number or "—",
                               lookup=issued.lookup_code or inv["reference_code"], amount=f"{inv['total_vnd']:,}".replace(",", "."),
                               link=link))
    await conn.execute("UPDATE invoices SET emailed_at = now() WHERE id = $1", inv["id"])


async def process_one(db, provider: EInvoiceProvider, inv: dict, *, settings, email_sender=None) -> str:
    max_attempts = settings.EINVOICE_MAX_ATTEMPTS
    try:
        if inv["status"] == "pending":
            tracking = await provider.create(inv)
            inv["tracking_code"] = tracking or None
            async with db.system_tx() as conn:
                await conn.execute("UPDATE invoices SET status = 'processing', tracking_code = $2, attempts = attempts + 1, "
                                   "last_error = NULL, next_attempt_at = now(), updated_at = now() WHERE id = $1",
                                   inv["id"], tracking or None)
            inv["status"] = "processing"
        res = await provider.check(inv)
    except PermanentError as exc:
        async with db.system_tx() as conn:
            await conn.execute("UPDATE invoices SET status = 'failed', last_error = $2, updated_at = now() WHERE id = $1",
                               inv["id"], str(exc)[:500])
        log.error("hóa đơn %s thất bại: %s", inv["reference_code"], exc)
        return "failed"
    except (TransientError, httpx.HTTPError) as exc:
        attempts = int(inv["attempts"]) + 1
        status = "failed" if attempts >= max_attempts else inv["status"]
        async with db.system_tx() as conn:
            await conn.execute("UPDATE invoices SET attempts = $2, status = $3, last_error = $4, "
                               "next_attempt_at = now() + $5::interval, updated_at = now() WHERE id = $1",
                               inv["id"], attempts, status, str(exc)[:500], backoff(attempts))
        log.warning("hóa đơn %s lỗi tạm thời (lần %s): %s", inv["reference_code"], attempts, exc)
        return "failed" if status == "failed" else "retry"
    async with db.system_tx() as conn:
        if res.status == "issued" and res.issued:
            done = await conn.fetchval(
                "UPDATE invoices SET status = 'issued', invoice_number = $2, lookup_code = $3, pdf_url = $4, "
                "issued_at = now(), last_error = NULL, updated_at = now() WHERE id = $1 AND status <> 'issued' "
                "RETURNING emailed_at IS NULL", inv["id"], res.issued.invoice_number, res.issued.lookup_code,
                res.issued.pdf_url)
            if done:
                try:
                    await _email_buyer(conn, email_sender, inv, res.issued, settings.WEB_URL)
                except Exception as exc:  # noqa: BLE001 - email lỗi không làm hỏng hóa đơn đã phát hành
                    log.warning("không gửi được email hóa đơn %s: %s", inv["reference_code"], exc)
            return "issued"
        if res.status == "failed":
            await conn.execute("UPDATE invoices SET status = 'failed', last_error = $2, updated_at = now() WHERE id = $1",
                               inv["id"], res.message[:500] or "failed")
            return "failed"
        nxt = res.retry_at if res.retry_at and res.retry_at > datetime.now(UTC) else datetime.now(UTC) + timedelta(seconds=30)
        await conn.execute("UPDATE invoices SET next_attempt_at = $2, updated_at = now() WHERE id = $1", inv["id"], nxt)
        return "pending"


async def process_invoices(db, settings, *, provider: EInvoiceProvider | None = None, email_sender=None,
                           invoice_id=None, signer=None) -> dict:
    if provider is None:
        provider = make_einvoice_provider(settings, pdf_url_for=mock_pdf_url(settings, signer) if signer else None)
    out: dict[str, int] = {}
    if provider is None:
        return out
    for inv in await _claim(db, invoice_id):
        r = await process_one(db, provider, inv, settings=settings, email_sender=email_sender)
        out[r] = out.get(r, 0) + 1
    return out
