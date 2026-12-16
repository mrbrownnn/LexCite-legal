"""Tải lịch sự HTML văn bản liệt kê trong manifest (trường `fetch_url`).

!!! ĐỌC TRƯỚC KHI CRAWL !!!
    - Đọc điều khoản sử dụng (Terms of Use) của trang nguồn TRƯỚC khi tải. Nhiều trang tổng hợp văn bản
      pháp luật thương mại cấm sao chép/crawl tự động và nội dung của họ (bản dịch, ghi chú, lược đồ hiệu
      lực) có thể được bảo hộ. Không crawl các trang đó nếu chưa có thỏa thuận bằng văn bản.
    - Ưu tiên nguồn chính thức: Cơ sở dữ liệu quốc gia về văn bản pháp luật (vbpl.vn) và Công báo
      (congbao.chinhphu.vn). Văn bản quy phạm pháp luật không phải đối tượng bảo hộ quyền tác giả
      (Điều 15 Luật Sở hữu trí tuệ), nhưng hạ tầng của trang vẫn phải được tôn trọng.
    - Module này tôn trọng robots.txt, giãn cách mặc định 3 giây giữa hai request tới cùng một host
      (hoặc Crawl-delay của robots.txt nếu lớn hơn), dùng User-Agent chung "legal-rag-ingest/0.1"
      (không chứa thông tin cá nhân), lưu bản HTML gốc vào data/raw/ và chỉ tải lại khi nội dung thay đổi
      (If-None-Match / If-Modified-Since). Đừng giảm delay để "chạy nhanh hơn".

    python -m core.ingest.crawl --manifest data/manifest.jsonl [--delay 3]

Mỗi dòng manifest có `fetch_url` sẽ được tải; file lưu ở `path` của dòng đó (nếu có) hoặc
data/raw/<số hiệu>.html. Metadata cache (ETag, Last-Modified, sha256) nằm ở file `.meta.json` cạnh bên.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

log = logging.getLogger("ingest.crawl")

USER_AGENT = "legal-rag-ingest/0.1"
DEFAULT_DELAY = 3.0
RAW_DIR = Path("data/raw")


class RobotsDisallowed(Exception):
    pass


@dataclass
class FetchResult:
    url: str
    path: Path
    status: int            # HTTP status (304 = không đổi)
    changed: bool          # nội dung khác bản cache trước
    from_cache: bool       # dùng bản cache (304)
    sha256: str = ""


def slugify(name: str) -> str:
    s = re.sub(r"[^0-9A-Za-zĐđ._-]+", "_", name).strip("_")
    return s.replace("Đ", "D").replace("đ", "d") or "doc"


class Crawler:
    def __init__(self, *, cache_dir: Path = RAW_DIR, delay: float = DEFAULT_DELAY, user_agent: str = USER_AGENT,
                 client: httpx.Client | None = None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic, timeout: float = 30.0):
        self.cache_dir, self.delay, self.user_agent = Path(cache_dir), delay, user_agent
        self.client = client or httpx.Client(timeout=timeout, follow_redirects=True)
        self.client.headers["User-Agent"] = user_agent
        self.sleep, self.clock = sleep, clock
        self._robots: dict[str, RobotFileParser] = {}   # netloc -> robots.txt đã đọc
        self._last: dict[str, float] = {}

    # ---------- lịch sự ----------
    def _wait(self, host: str) -> None:
        delay = self.delay
        rp = self._robots.get(host)
        if rp is not None and (cd := rp.crawl_delay(self.user_agent)):
            delay = max(delay, float(cd))
        if host in self._last:
            remaining = self._last[host] + delay - self.clock()
            if remaining > 0:
                self.sleep(remaining)
        self._last[host] = self.clock()

    def robots(self, url: str) -> RobotFileParser:
        parts = urlsplit(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if parts.netloc not in self._robots:
            rp = RobotFileParser(f"{host}/robots.txt")
            self._wait(parts.netloc)
            try:
                r = self.client.get(f"{host}/robots.txt")
                if r.status_code in (401, 403):
                    rp.disallow_all = True
                elif r.status_code >= 400:
                    rp.allow_all = True
                else:
                    rp.parse(r.text.splitlines())
            except httpx.HTTPError as e:
                # Không đọc được robots.txt: thận trọng, không crawl host này.
                log.warning("không đọc được robots.txt của %s: %s", host, e)
                rp.disallow_all = True
            rp.modified()  # đánh dấu đã đọc (crawl_delay() trả None nếu chưa có mốc thời gian)
            self._robots[parts.netloc] = rp
        return self._robots[parts.netloc]

    def allowed(self, url: str) -> bool:
        return self.robots(url).can_fetch(self.user_agent, url)

    # ---------- tải ----------
    @staticmethod
    def _meta_path(path: Path) -> Path:
        return path.with_name(path.name + ".meta.json")

    def fetch(self, url: str, dest: Path) -> FetchResult:
        if urlsplit(url).scheme not in ("http", "https"):
            raise ValueError(f"chỉ hỗ trợ http(s): {url}")
        if not self.allowed(url):
            raise RobotsDisallowed(url)
        dest = Path(dest)
        meta_p = self._meta_path(dest)
        meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.exists() and dest.exists() else {}
        headers = {}
        if meta.get("url") == url:
            if meta.get("etag"):
                headers["If-None-Match"] = meta["etag"]
            if meta.get("last_modified"):
                headers["If-Modified-Since"] = meta["last_modified"]
        self._wait(urlsplit(url).netloc)
        r = self.client.get(url, headers=headers)
        if r.status_code == 304 and dest.exists():
            log.info("không đổi (304): %s", url)
            return FetchResult(url, dest, 304, changed=False, from_cache=True, sha256=meta.get("sha256", ""))
        r.raise_for_status()
        text = r.text
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        changed = digest != meta.get("sha256")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if changed or not dest.exists():
            dest.write_text(text, encoding="utf-8")
        meta_p.write_text(json.dumps({
            "url": url, "etag": r.headers.get("ETag", ""), "last_modified": r.headers.get("Last-Modified", ""),
            "sha256": digest, "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        log.info("%s: %s", "đã tải (mới/đổi)" if changed else "không đổi", url)
        return FetchResult(url, dest, r.status_code, changed=changed, from_cache=False, sha256=digest)


def manifest_entries(manifest: Path) -> list[dict]:
    out = []
    for line in Path(manifest).read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            out.append(json.loads(line))
    return out


def dest_for(entry: dict, manifest: Path, cache_dir: Path = RAW_DIR) -> Path:
    if entry.get("path"):
        p = Path(entry["path"])
        return p if p.is_absolute() else Path(manifest).parent / p
    name = entry.get("doc_id") or hashlib.sha1(entry["fetch_url"].encode()).hexdigest()[:16]
    return Path(cache_dir) / f"{slugify(name)}.html"


def crawl_manifest(manifest: Path, crawler: Crawler) -> list[FetchResult]:
    """Tải mọi dòng có fetch_url. Lỗi một dòng không dừng cả job (được ghi log)."""
    results: list[FetchResult] = []
    for entry in manifest_entries(manifest):
        url = entry.get("fetch_url")
        if not url:
            continue
        try:
            results.append(crawler.fetch(url, dest_for(entry, manifest, crawler.cache_dir)))
        except RobotsDisallowed:
            log.warning("robots.txt không cho phép: %s", url)
        except (httpx.HTTPError, OSError) as e:
            log.error("lỗi tải %s: %s", url, e)
    return results


def main() -> None:
    ap = argparse.ArgumentParser(description="Tải HTML văn bản theo manifest (đọc docstring module trước!)")
    ap.add_argument("--manifest", default="data/manifest.jsonl", type=Path)
    ap.add_argument("--cache-dir", default=RAW_DIR, type=Path)
    ap.add_argument("--delay", default=DEFAULT_DELAY, type=float)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    res = crawl_manifest(args.manifest, Crawler(cache_dir=args.cache_dir, delay=max(args.delay, 1.0)))
    log.info("xong: %d file, %d thay đổi", len(res), sum(r.changed for r in res))


if __name__ == "__main__":
    main()
