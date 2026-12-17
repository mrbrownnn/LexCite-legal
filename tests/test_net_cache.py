"""IP client sau proxy, khóa IPv6 /64, bucket cục bộ, LRU có TTL, chữ ký HMAC (không cần Postgres/Redis)."""
from __future__ import annotations

import time

from apps.api.cache import TTLCache
from apps.api.middleware.rate_limit import LocalBuckets, classify
from apps.api.net import ip_bucket, resolve_client_ip
from apps.api.settings import Settings
from apps.api.signing import Signer

TRUSTED = ("127.0.0.1/32", "10.0.0.0/8", "::1/128")


def test_untrusted_peer_ignores_forwarded_for():
    assert resolve_client_ip("203.0.113.9", "1.2.3.4", TRUSTED) == "203.0.113.9"


def test_trusted_peer_uses_rightmost_untrusted_hop():
    # client tự ghi "6.6.6.6" ở bên trái: bỏ qua; proxy nội bộ 10.0.0.5 ở giữa: bỏ qua
    assert resolve_client_ip("127.0.0.1", "6.6.6.6, 198.51.100.7, 10.0.0.5", TRUSTED) == "198.51.100.7"
    assert resolve_client_ip("10.1.2.3", "198.51.100.7", TRUSTED) == "198.51.100.7"


def test_forwarded_for_garbage_and_ports():
    assert resolve_client_ip("127.0.0.1", "not-an-ip", TRUSTED) == "127.0.0.1"
    assert resolve_client_ip("127.0.0.1", "198.51.100.7:4321", TRUSTED) == "198.51.100.7"
    assert resolve_client_ip("127.0.0.1", "[2001:db8::1]:443", TRUSTED) == "2001:db8::1"
    # toàn bộ chuỗi là proxy tin cậy: lấy hop xa nhất
    assert resolve_client_ip("127.0.0.1", "10.0.0.9, 10.0.0.5", TRUSTED) == "10.0.0.9"


def test_ipv6_bucketed_by_64():
    a = ip_bucket("2001:db8:1:2:aaaa::1")
    assert a == ip_bucket("2001:db8:1:2:ffff:ffff:ffff:ffff") == "2001:db8:1:2::/64"
    assert a != ip_bucket("2001:db8:1:3::1")
    assert ip_bucket("198.51.100.7") == "198.51.100.7"
    assert ip_bucket(resolve_client_ip("::ffff:198.51.100.7", None, TRUSTED)) == "198.51.100.7"
    assert ip_bucket(None) == "unknown"


def test_classify_groups():
    s = Settings(_env_file=None)
    assert classify("POST", "/api/v1/auth/register", False, s)[0] == "register"
    assert classify("POST", "/api/v1/auth/login", False, s)[0] == "auth"
    assert classify("POST", "/api/v1/auth/refresh", True, s)[0] == "auth"
    assert classify("GET", "/api/v1/plans", False, s)[0] == "public"
    assert classify("GET", "/api/v1/share/abc", False, s)[0] == "public"
    assert classify("POST", "/api/v1/sales/leads", False, s)[0] == "sales"
    assert classify("POST", "/api/v1/guest/session", False, s)[0] == "guest"
    assert classify("GET", "/api/v1/me", True, s)[0] == "authed"
    assert classify("GET", "/api/v1/me", False, s)[0] == "anon"
    assert classify("GET", "/healthz", False, s) is None
    assert classify("OPTIONS", "/api/v1/me", False, s) is None


def test_local_bucket_limits_and_refills():
    b = LocalBuckets(max_keys=2)
    assert all(b.hit("k", 3, 1000.0, 1).allowed for _ in range(3))
    r = b.hit("k", 3, 0.001, 1)
    assert not r.allowed and r.retry_after > 0
    b.hit("a", 3, 1.0, 1)
    b.hit("b", 3, 1.0, 1)
    assert len(b._b) == 2  # LRU: khóa cũ nhất bị bỏ


def test_ttl_cache_lru_and_expiry():
    c = TTLCache(maxsize=2, ttl=60)
    c.set("a", 1)
    c.set("b", 2)
    assert c.get("a") == 1      # a mới dùng -> b cũ nhất
    c.set("c", 3)
    assert c.get("b") is None and c.get("a") == 1 and c.get("c") == 3
    c.set("x", 1, ttl=0.01)
    time.sleep(0.02)
    assert c.get("x", "miss") == "miss"
    c.set("ns:1", 1)
    c.set("ns:2", 2)
    assert c.delete_prefix("ns:") == 2


def test_signer_verify_and_rotation():
    old, new = Signer([b"old"]), Signer([b"old", b"new"])
    t = old.sign("guest", "g1:abc:123")
    assert new.verify("guest", t) == "g1:abc:123"           # khóa cũ vẫn xác minh được
    assert new.verify("register", t) is None                 # khác mục đích
    assert new.verify("guest", t[:-2] + "xx") is None
    assert Signer([b"new"]).verify("guest", new.sign("guest", "p")) == "p"
