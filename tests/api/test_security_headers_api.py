"""Header bảo mật trên phản hồi thật của API."""


async def test_security_headers_on_api_responses(client):
    r = await client.get("/api/v1/plans")
    assert r.headers["Content-Security-Policy"].startswith("default-src 'none'")
    assert r.headers["X-Content-Type-Options"] == "nosniff" and "Strict-Transport-Security" not in r.headers
