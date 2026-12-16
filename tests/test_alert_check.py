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
