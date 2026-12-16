import json

import httpx
import pytest

from core.ingest.crawl import USER_AGENT, Crawler, RobotsDisallowed, crawl_manifest

ROBOTS = "User-agent: *\nDisallow: /private/\nCrawl-delay: 5\n"
PAGE = "<html><body><p>Điều 1. Phạm vi</p></body></html>"


class Site:
    def __init__(self):
        self.calls: list[httpx.Request] = []
        self.etag = '"v1"'
        self.body = PAGE

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.calls.append(req)
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        if req.url.path.startswith("/doc/"):
            if req.headers.get("If-None-Match") == self.etag:
                return httpx.Response(304)
            return httpx.Response(200, text=self.body, headers={"ETag": self.etag,
                                                                 "Last-Modified": "Wed, 01 Jan 2025 00:00:00 GMT"})
        return httpx.Response(404)


@pytest.fixture
def site():
    return Site()


@pytest.fixture
def crawler(site, tmp_path):
    sleeps: list[float] = []
    t = [0.0]

    def sleep(s):
        sleeps.append(s)
        t[0] += s

    c = Crawler(cache_dir=tmp_path / "raw", delay=3.0, client=httpx.Client(transport=httpx.MockTransport(site)),
                sleep=sleep, clock=lambda: t[0])
    c.sleeps = sleeps
    return c


def test_fetch_cache_and_conditional(crawler, site, tmp_path):
    dest = tmp_path / "raw" / "a.html"
    r1 = crawler.fetch("https://vbpl.example/doc/1", dest)
    assert r1.status == 200 and r1.changed and dest.read_text(encoding="utf-8") == PAGE
    assert all(c.headers["User-Agent"] == USER_AGENT for c in site.calls)
    meta = json.loads((tmp_path / "raw" / "a.html.meta.json").read_text())
    assert meta["etag"] == '"v1"' and meta["last_modified"]

    r2 = crawler.fetch("https://vbpl.example/doc/1", dest)
    assert r2.status == 304 and not r2.changed and r2.from_cache
    assert site.calls[-1].headers["If-None-Match"] == '"v1"'
    assert site.calls[-1].headers["If-Modified-Since"] == "Wed, 01 Jan 2025 00:00:00 GMT"

    site.etag, site.body = '"v2"', PAGE.replace("Phạm vi", "Đối tượng")
    r3 = crawler.fetch("https://vbpl.example/doc/1", dest)
    assert r3.changed and "Đối tượng" in dest.read_text(encoding="utf-8")
    # robots.txt chỉ đọc một lần; Crawl-delay 5s > delay 3s được tôn trọng giữa các request cùng host
    assert sum(1 for c in site.calls if c.url.path == "/robots.txt") == 1
    assert crawler.sleeps and all(s == pytest.approx(5.0) for s in crawler.sleeps)


def test_robots_disallow(crawler, tmp_path):
    with pytest.raises(RobotsDisallowed):
        crawler.fetch("https://vbpl.example/private/x", tmp_path / "x.html")


def test_robots_unreachable_blocks(tmp_path):
    def boom(req):
        raise httpx.ConnectError("down")

    c = Crawler(cache_dir=tmp_path, client=httpx.Client(transport=httpx.MockTransport(boom)), sleep=lambda s: None)
    assert not c.allowed("https://down.example/doc/1")


def test_crawl_manifest(crawler, site, tmp_path):
    m = tmp_path / "manifest.jsonl"
    m.write_text("\n".join([
        "# comment",
        json.dumps({"doc_id": "45/2019/QH14", "fetch_url": "https://vbpl.example/doc/45"}),
        json.dumps({"path": "local.txt", "title": "không có fetch_url"}),
        json.dumps({"path": "raw/b.html", "fetch_url": "https://vbpl.example/doc/b"}),
        json.dumps({"doc_id": "x", "fetch_url": "https://vbpl.example/private/y"}),
        json.dumps({"doc_id": "y", "fetch_url": "https://vbpl.example/missing"}),
    ]), encoding="utf-8")
    res = crawl_manifest(m, crawler)
    assert [r.path.name for r in res] == ["45_2019_QH14.html", "b.html"]
    assert (tmp_path / "raw" / "b.html").exists()
