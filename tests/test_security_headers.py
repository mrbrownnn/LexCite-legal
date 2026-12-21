"""Header bảo mật của API (apps/api/main.security_header_values)."""
from apps.api.main import API_CSP, security_header_values
from apps.api.settings import Settings


def test_api_headers_dev():
    h = security_header_values(Settings(ENV="dev", _env_file=None), "/api/v1/plans")
    assert h["Content-Security-Policy"] == API_CSP and "frame-ancestors 'none'" in API_CSP
    assert h["X-Content-Type-Options"] == "nosniff" and h["X-Frame-Options"] == "DENY"
    assert h["Referrer-Policy"] == "no-referrer" and "camera=()" in h["Permissions-Policy"]
    assert "Strict-Transport-Security" not in h


def test_api_headers_prod_hsts_and_docs_exempt():
    s = Settings(ENV="prod", PROMPT_CANARY="x" * 32, _env_file=None)
    assert security_header_values(s, "/api/v1/plans")["Strict-Transport-Security"].startswith("max-age=")
    assert "Content-Security-Policy" not in security_header_values(Settings(_env_file=None), "/api/docs")
