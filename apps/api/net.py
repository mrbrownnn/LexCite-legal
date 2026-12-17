"""Địa chỉ IP thật của client sau reverse proxy.

- Chỉ tin X-Forwarded-For khi kết nối trực tiếp đến từ một proxy trong TRUSTED_PROXIES.
- Đọc X-Forwarded-For từ phải sang trái, bỏ qua các hop là proxy tin cậy; hop đầu tiên không tin cậy là client.
  (Giá trị bên trái do client tự ghi, không bao giờ dùng trực tiếp.)
- IPv6 gom theo /64 khi làm khóa giới hạn tốc độ (một thuê bao thường có cả dải /64).
"""
from __future__ import annotations

import ipaddress
from functools import lru_cache

Network = ipaddress.IPv4Network | ipaddress.IPv6Network


@lru_cache(maxsize=32)
def parse_networks(spec: tuple[str, ...]) -> tuple[Network, ...]:
    out = []
    for item in spec:
        item = item.strip()
        if item:
            out.append(ipaddress.ip_network(item, strict=False))
    return tuple(out)


def _ip(value: str | None):
    if not value:
        return None
    v = value.strip().strip('"')
    if v.startswith("[") and "]" in v:                 # [2001:db8::1]:443
        v = v[1:v.index("]")]
    elif v.count(":") == 1 and "." in v:               # 1.2.3.4:5678
        v = v.split(":", 1)[0]
    try:
        ip = ipaddress.ip_address(v)
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        return ip.ipv4_mapped
    return ip


def _trusted(ip, networks: tuple[Network, ...]) -> bool:
    return any(ip.version == n.version and ip in n for n in networks)


def resolve_client_ip(peer: str | None, forwarded_for: str | None, trusted: tuple[str, ...]) -> str | None:
    """IP client từ địa chỉ peer của socket và header X-Forwarded-For (có thể nhiều header đã nối bằng dấu phẩy)."""
    nets = parse_networks(tuple(trusted))
    peer_ip = _ip(peer)
    if peer_ip is None:
        return peer or None
    if not forwarded_for or not _trusted(peer_ip, nets):
        return str(peer_ip)
    hops = [h for h in (p.strip() for p in forwarded_for.split(",")) if h]
    client = peer_ip
    for hop in reversed(hops):
        ip = _ip(hop)
        if ip is None:          # hop rác: dừng ở hop tin cậy gần nhất
            break
        client = ip
        if not _trusted(ip, nets):
            break
    return str(client)


def ip_bucket(ip: str | None) -> str:
    """Khóa giới hạn tốc độ cho một IP: IPv4 nguyên địa chỉ, IPv6 theo dải /64."""
    if not ip:
        return "unknown"
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return "unknown"
    if isinstance(addr, ipaddress.IPv6Address):
        return str(ipaddress.IPv6Network(f"{addr}/64", strict=False))
    return str(addr)


def request_client_ip(request) -> str | None:
    """IP client của một request Starlette (ghi nhớ trong request.state)."""
    cached = getattr(request.state, "client_ip", None)
    if cached is not None:
        return cached or None
    settings = request.app.state.settings
    peer = request.client.host if request.client else None
    xff = ",".join(request.headers.getlist("x-forwarded-for"))
    ip = resolve_client_ip(peer, xff, tuple(settings.TRUSTED_PROXIES))
    request.state.client_ip = ip or ""
    return ip


def scope_client_ip(scope, trusted: tuple[str, ...]) -> str | None:
    """Như request_client_ip nhưng cho middleware ASGI thuần (đọc thẳng từ scope)."""
    state = scope.setdefault("state", {})
    if "client_ip" in state:
        return state["client_ip"] or None
    client = scope.get("client")
    peer = client[0] if client else None
    xff = ",".join(v.decode("latin-1") for k, v in scope.get("headers") or [] if k == b"x-forwarded-for")
    ip = resolve_client_ip(peer, xff, trusted)
    state["client_ip"] = ip or ""
    return ip
