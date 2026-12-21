from types import SimpleNamespace

import pytest

from apps.api.sentry import init_sentry, scrub_event


def _settings(**kw):
    base = {"SENTRY_DSN": "", "SENTRY_ENVIRONMENT": "", "SENTRY_RELEASE": "",
            "SENTRY_TRACES_SAMPLE_RATE": 0.0, "ENV": "test"}
    return SimpleNamespace(**{**base, **kw})


def test_disabled_without_dsn():
    assert init_sentry(_settings()) is False


def test_init_with_dsn_sets_privacy_options(monkeypatch):
    sentry_sdk = pytest.importorskip("sentry_sdk")
    seen = {}
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: seen.update(kw))
    assert init_sentry(_settings(SENTRY_DSN="https://k@example.invalid/1", SENTRY_RELEASE="abc",
                                 SENTRY_TRACES_SAMPLE_RATE=0.2)) is True
    assert seen["send_default_pii"] is False and seen["max_request_body_size"] == "never"
    assert seen["include_local_variables"] is False and seen["before_send"] is scrub_event
    assert seen["environment"] == "test" and seen["release"] == "abc" and seen["traces_sample_rate"] == 0.2


def test_scrub_event_drops_bodies_and_pii():
    event = {
        "request": {"url": "https://x/api/v1/chat", "data": '{"question": "tôi tên A, sđt 0912345678"}',
                    "cookies": {"refresh": "t"}, "query_string": "code=secret",
                    "headers": {"Authorization": "Bearer t", "User-Agent": "ua", "X-Forwarded-For": "1.2.3.4"}},
        "user": {"ip_address": "1.2.3.4"},
        "message": "lỗi cho a@b.vn",
        "logentry": {"message": "gửi %s", "params": ["a@b.vn"]},
        "exception": {"values": [{"value": "CCCD 012345678901 sai",
                                  "stacktrace": {"frames": [{"function": "f", "vars": {"q": "bí mật"}}]}}]},
        "breadcrumbs": {"values": [{"message": "gọi 0912345678", "data": {"body": "x"}}]},
    }
    out = scrub_event(event)
    req = out["request"]
    assert "data" not in req and "cookies" not in req and "query_string" not in req
    assert req["headers"] == {"User-Agent": "ua"}
    assert "user" not in out and "a@b.vn" not in out["message"]
    assert "params" not in out["logentry"]
    exc = out["exception"]["values"][0]
    assert "012345678901" not in exc["value"] and "vars" not in exc["stacktrace"]["frames"][0]
    crumb = out["breadcrumbs"]["values"][0]
    assert "0912345678" not in crumb["message"] and "data" not in crumb
