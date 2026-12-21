import json

import httpx

from scripts.alert_check import Metrics, Thresholds, evaluate, main, send_telegram


def test_evaluate_thresholds():
    t = Thresholds(error_rate=0.05, p95_ms=10000, min_requests=20, errors_per_hour=50, cost_usd=40)
    assert evaluate(Metrics(requests=100, errors=2, p95_ms=5000, cost_today_usd=1), t) == []
    alerts = evaluate(Metrics(requests=100, errors=10, p95_ms=12000, cost_today_usd=45, errors_last_hour=60), t)
    assert len(alerts) == 4
    # Ít request: không xét tỷ lệ lỗi / p95
    assert evaluate(Metrics(requests=5, errors=5, p95_ms=99999), t) == []


def test_thresholds_from_env(monkeypatch):
    monkeypatch.setenv("LLM_DAILY_COST_CAP_USD", "10")
    monkeypatch.delenv("ALERT_COST_USD", raising=False)
    assert Thresholds.from_env().cost_usd == 8.0


def test_send_telegram_and_main(monkeypatch):
    sent = []

    def handler(req: httpx.Request):
        sent.append((req.url.path, json.loads(req.content)))
        return httpx.Response(200, json={"ok": True})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert send_telegram("xin chào", "TOKEN", "123", client)
    assert sent[0][0] == "/botTOKEN/sendMessage" and sent[0][1]["chat_id"] == "123"

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "TOKEN")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123")
    monkeypatch.setenv("ALERT_COST_USD", "1")
    sent.clear()
    assert main([], metrics=Metrics(requests=1, cost_today_usd=5), client=client) == 2
    assert "Chi phí LLM" in sent[0][1]["text"]
    sent.clear()
    assert main([], metrics=Metrics(requests=1, cost_today_usd=0.1), client=client) == 0
    assert not sent
    assert main(["--dry-run"], metrics=Metrics(cost_today_usd=5), client=client) == 2 and not sent


def test_send_telegram_failure():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"ok": False})))
    assert not send_telegram("x", "bad", "1", client)


# ------------------------------------------------------------------ job / thanh toán / ghi trễ / sao lưu
from datetime import UTC, datetime

from scripts.alert_check import (
    OpsMetrics,
    OpsThresholds,
    _parse_jobs,
    collect_redis_ops,
    evaluate_ops,
    send_email,
)


class FakeRedis:
    def __init__(self, jobs=None, counters=None, streams=None):
        self.jobs, self.kv, self.streams = jobs or {}, dict(counters or {}), streams or {}

    def hgetall(self, key):
        assert key == "metrics:jobs"
        return {k.encode(): json.dumps(v).encode() for k, v in self.jobs.items()}

    def mget(self, keys):
        return [self.kv.get(k) for k in keys]

    def get(self, key):
        return self.kv.get(key)

    def set(self, key, value):
        self.kv[key] = value

    def xlen(self, key):
        return len(self.streams.get(key, []))

    def xrange(self, key, count=None):
        return [(i, {}) for i in self.streams.get(key, [])[:count]]


def test_parse_jobs():
    assert _parse_jobs("jobs_billing=30, jobs_daily=1560;x=") == {"jobs_billing": 30.0, "jobs_daily": 1560.0}


def test_evaluate_ops_all_green_and_all_red():
    now = 1_800_000_000.0
    t = OpsThresholds(require_jobs=True)
    ok = OpsMetrics(jobs={"jobs_billing": {"ts": now - 60, "ok": True}, "jobs_daily": {"ts": now - 3600, "ok": True}},
                    backup_age_h=3, verify_age_h=3, now=now)
    assert evaluate_ops(ok, t) == []
    bad = OpsMetrics(jobs={"jobs_billing": {"ts": now - 3600, "ok": True}, "jobs_daily": {"ts": now, "ok": False}},
                     failed_orders=4, failed_invoices=1, webhook_errors=9, wb_backlog=6000, wb_oldest_age_s=1800,
                     wb_dead_new=2, backup_age_h=float("inf"), verify_age_h=50, now=now)
    alerts = evaluate_ops(bad, t)
    text = "\n".join(alerts)
    assert len(alerts) == 10
    for needle in ("jobs_billing không chạy 60 phút", "jobs_daily lần chạy cuối LỖI", "4 đơn thanh toán",
                   "hóa đơn điện tử", "9 webhook", "tồn đọng 6000", "kẹt", ":dead", "chưa có bản", "50 giờ"):
        assert needle in text
    # Job chưa từng chạy: chỉ báo ở prod; không cấu hình backup dir: không xét
    assert evaluate_ops(OpsMetrics(now=now), OpsThresholds(require_jobs=False)) == []
    assert len(evaluate_ops(OpsMetrics(now=now), OpsThresholds(require_jobs=True))) == 2


def test_collect_redis_ops():
    now = datetime(2026, 12, 21, 10, 30, tzinfo=UTC)
    old_ms = int(now.timestamp() * 1000) - 20 * 60 * 1000
    r = FakeRedis(jobs={"jobs_billing": {"ts": 1, "ok": True}},
                  counters={"metrics:webhook_errors:2026122110": "2", "metrics:webhook_errors:2026122105": "3",
                            "metrics:webhook_errors:2026122104": "100"},
                  streams={"wb:events": [f"{old_ms}-0".encode(), b"9999999999999-0"],
                           "wb:events:dead": [b"1-0", b"2-0"]})
    m = OpsMetrics(now=now.timestamp())
    collect_redis_ops(r, m, 6, "wb:events", now)
    assert m.jobs["jobs_billing"]["ok"] is True
    assert m.webhook_errors == 5                      # giờ 04 nằm ngoài cửa sổ 6 giờ
    assert m.wb_backlog == 2 and round(m.wb_oldest_age_s) == 1200
    assert m.wb_dead_new == 2
    m2 = OpsMetrics(now=now.timestamp())
    collect_redis_ops(r, m2, 6, "wb:events", now)
    assert m2.wb_dead_new == 0                        # đã thấy: không báo lại


def test_send_email_resend_and_smtp(monkeypatch):
    seen = []
    client = httpx.Client(transport=httpx.MockTransport(
        lambda req: seen.append(json.loads(req.content)) or httpx.Response(200, json={"id": "x"})))
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setenv("EMAIL_FROM", "ops@example.com")
    assert send_email("s", "body", ["a@example.com"], client=client)
    assert seen[0]["to"] == ["a@example.com"] and seen[0]["from"] == "ops@example.com"

    monkeypatch.delenv("RESEND_API_KEY")
    assert not send_email("s", "body", ["a@example.com"])          # không có SMTP_HOST
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            sent.append(("connect", host, port))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self):
            sent.append(("tls",))

        def login(self, u, p):
            sent.append(("login", u))

        def send_message(self, msg):
            sent.append(("send", msg["To"], msg["Subject"]))

    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_USER", "u")
    assert send_email("s", "body", ["a@example.com", "b@example.com"], smtp_factory=FakeSMTP)
    assert sent == [("connect", "smtp.example.com", 587), ("tls",), ("login", "u"),
                    ("send", "a@example.com, b@example.com", "s")]


def test_main_sends_ops_alert_by_email(monkeypatch):
    for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "RESEND_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("ALERT_EMAIL_TO", "oncall@example.com")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_STARTTLS", "false")
    got = []

    class FakeSMTP:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def send_message(self, msg):
            got.append(msg.get_content())

    rc = main([], metrics=Metrics(), ops=OpsMetrics(failed_invoices=2), smtp_factory=FakeSMTP)
    assert rc == 2 and "hóa đơn điện tử" in got[0]
