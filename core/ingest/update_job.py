"""Job cập nhật hằng ngày: tải lại -> nạp lại -> dựng lại graph + hiệu lực -> Postgres -> báo thay đổi.

    python -m core.ingest.update_job [--manifest data/manifest.jsonl] [--corpus data/corpus.json]
                                     [--no-crawl] [--confirm-edges] [--dry-run]
                                     [--check-sources] [--discover] [--apply-manifest]
                                     [--summary-json out.json] [--summary-md out.md] [--changelog data/CHANGELOG_CORPUS.md]

Các bước:
 1. Tải lại HTML theo manifest (core/ingest/crawl.py, tôn trọng robots.txt, có giãn cách, ETag).
 2. Dựng lại TOÀN BỘ corpus (hiệu lực là quan hệ chéo giữa văn bản: một văn bản sửa đổi mới có thể
    làm thay đổi chunk của văn bản cũ, nên không nạp từng phần).
 3. So với corpus trước (data/corpus.json): văn bản thêm/bỏ/đổi, điều khoản thay đổi.
 4. Ghi corpus.json mới; nếu có DATABASE_URL: nạp Postgres và Neo4j (idempotent, chỉ embed chunk đổi), xóa văn bản bị gỡ.
 5. Nếu có REDIS_URL và có thay đổi: SADD doc_id vào `corpus:changed` (TTL 7 ngày) và PUBLISH lên
    `corpus:reload` JSON {"doc_ids": [...], "provision_ids": [...], "at": "..."}; API nghe kênh này để
    nạp lại corpus và xóa semantic cache theo doc_id (SemanticCache.invalidate_docs).
 6. In tóm tắt. Mã thoát 0 khi thành công (kể cả không có thay đổi).

Kiểm tra nguồn (chạy hằng ngày trên GitHub Actions, .github/workflows/corpus-update.yml):
 - `--check-sources`: đọc thuộc tính chính thức trong HTML vbpl.vn vừa tải (effStatus, effFrom, effTo) và so với
   manifest. Trạng thái vbpl đổi so với lần trước (`vbpl_status`, hoặc `status` nếu chưa có) hoặc ngày hiệu lực /
   hết hiệu lực khác manifest (hoặc khác `vbpl_effective_date` / `vbpl_expiry_date`: giá trị vbpl đã biết khi
   manifest cố ý ghi khác, ví dụ theo toàn văn) -> một `SourceChange`. Văn bản "Chưa có hiệu lực" đã tới ngày hiệu lực cũng được báo.
 - `--discover`: đọc sitemap vbpl.vn (được robots.txt cho phép) và liệt kê văn bản CHƯA có trong manifest mà
   đường dẫn nhắc tới số hiệu của một văn bản trong manifest (thường là văn bản sửa đổi / hướng dẫn mới).
   Chỉ báo cáo, không tự thêm: metadata pháp lý phải được người xác minh.
 - `--apply-manifest`: ghi thay đổi trạng thái vào manifest (đánh dấu `needs_review: true`) và thêm mục vào
   changelog. Workflow mở PR từ thay đổi đó; KHÔNG bao giờ tự merge dữ liệu pháp lý.
 - `--summary-json` / `--summary-md`: tóm tắt máy đọc được (và bản markdown cho thân PR).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from core.corpus import Corpus
from core.models import Chunk, ValidityStatus

log = logging.getLogger("ingest.update_job")

CHANGED_KEY = "corpus:changed"
RELOAD_CHANNEL = "corpus:reload"
CHANGED_TTL_S = 7 * 86400


@dataclass
class CorpusDiff:
    added_docs: list[str] = field(default_factory=list)
    removed_docs: list[str] = field(default_factory=list)
    changed_docs: list[str] = field(default_factory=list)      # mọi doc_id bị ảnh hưởng (gồm văn bản sửa đổi)
    changed_provisions: list[str] = field(default_factory=list)
    added_chunks: int = 0
    removed_chunks: int = 0
    modified_chunks: int = 0
    edges_added: int = 0
    edges_removed: int = 0

    @property
    def empty(self) -> bool:
        return not (self.added_docs or self.removed_docs or self.changed_docs or self.changed_provisions
                    or self.edges_added or self.edges_removed)


def _chunk_sig(c: Chunk) -> tuple:
    return (c.text, c.breadcrumb, c.citation, c.valid_from, c.valid_to, tuple(c.amended_by), c.source_doc_id,
            c.legal_field, c.kind)


def _doc_sig(d) -> tuple:
    # dict (Document.extra) so theo nội dung, không theo thứ tự khóa: jsonb trong Postgres sắp lại khóa.
    def norm(v) -> str:
        return json.dumps(v, sort_keys=True, ensure_ascii=False, default=str) if isinstance(v, dict) else str(v)

    return tuple(sorted((k, norm(v)) for k, v in asdict(d).items()))


def diff_corpora(old: Corpus | None, new: Corpus) -> CorpusDiff:
    old = old or Corpus()
    d = CorpusDiff()
    d.added_docs = sorted(set(new.docs) - set(old.docs))
    d.removed_docs = sorted(set(old.docs) - set(new.docs))
    docs: set[str] = set(d.added_docs) | set(d.removed_docs)
    docs |= {k for k in set(new.docs) & set(old.docs) if _doc_sig(new.docs[k]) != _doc_sig(old.docs[k])}

    provs: set[str] = set()

    def touch(c: Chunk) -> None:
        provs.add(c.provision_id)
        docs.add(c.doc_id)
        if c.source_doc_id:
            docs.add(c.source_doc_id)

    for cid in set(new.chunks) - set(old.chunks):
        d.added_chunks += 1
        touch(new.chunks[cid])
    for cid in set(old.chunks) - set(new.chunks):
        d.removed_chunks += 1
        touch(old.chunks[cid])
    for cid in set(new.chunks) & set(old.chunks):
        if _chunk_sig(new.chunks[cid]) != _chunk_sig(old.chunks[cid]):
            d.modified_chunks += 1
            touch(new.chunks[cid])
            touch(old.chunks[cid])
    for k in set(new.articles) | set(old.articles):
        if new.articles.get(k) != old.articles.get(k):
            docs.add(k.split(":")[0])

    old_e = {(e.src, e.dst, e.type) for e in old.edges}
    new_e = {(e.src, e.dst, e.type) for e in new.edges}
    d.edges_added, d.edges_removed = len(new_e - old_e), len(old_e - new_e)
    for src, dst, _ in new_e ^ old_e:
        docs.add(src.split(":")[0])
        if dst.split(":")[0] in new.docs or dst.split(":")[0] in old.docs:
            docs.add(dst.split(":")[0])

    d.changed_docs = sorted(docs)
    d.changed_provisions = sorted(provs)
    return d


def notify_redis(diff: CorpusDiff, redis_client: Any) -> int:
    """Ghi doc_id thay đổi vào `corpus:changed` và phát `corpus:reload`. Trả về số subscriber nhận được."""
    if diff.empty:
        return 0
    if diff.changed_docs:
        redis_client.sadd(CHANGED_KEY, *diff.changed_docs)
        redis_client.expire(CHANGED_KEY, CHANGED_TTL_S)
    msg = json.dumps({"doc_ids": diff.changed_docs, "provision_ids": diff.changed_provisions,
                      "removed_docs": diff.removed_docs, "at": datetime.now(UTC).isoformat(timespec="seconds")},
                     ensure_ascii=False)
    return int(redis_client.publish(RELOAD_CHANNEL, msg) or 0)


def summary(diff: CorpusDiff, new: Corpus) -> str:
    lines = [
        (f"Corpus: {len(new.docs)} văn bản, {len(new.chunks)} chunk, {len(new.edges)} cạnh "
        f"({len(new.uncertain_edges)} cạnh chờ xác nhận)"),
        f"Văn bản mới: {', '.join(diff.added_docs) or '-'}",
        f"Văn bản bị gỡ: {', '.join(diff.removed_docs) or '-'}",
        f"Văn bản bị ảnh hưởng: {', '.join(diff.changed_docs) or '-'}",
        (f"Chunk: +{diff.added_chunks} / -{diff.removed_chunks} / ~{diff.modified_chunks}; "
        f"cạnh: +{diff.edges_added} / -{diff.edges_removed}"),
        f"Điều khoản thay đổi ({len(diff.changed_provisions)}): "
        + (", ".join(diff.changed_provisions[:20]) + (" ..." if len(diff.changed_provisions) > 20 else "") or "-"),
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------- kiểm tra nguồn chính thức

STATUS_VALUES = {s.value for s in ValidityStatus}
# Tên trạng thái trên vbpl.vn khác tên trong ValidityStatus
VBPL_STATUS_ALIASES = {"Hết hiệu lực toàn bộ": ValidityStatus.HET_HIEU_LUC.value}
SITEMAPS = ("https://vbpl.vn/sitemap/1.xml", "https://vbpl.vn/sitemap/2.xml")  # văn bản trung ương


@dataclass
class SourceChange:
    doc_id: str
    field: str              # status | effective_date | expiry_date | effective_date_passed
    manifest_value: str
    official_value: str
    source_url: str = ""

    def describe(self) -> str:
        if self.field == "effective_date_passed":
            return (f"{self.doc_id}: đã tới ngày hiệu lực {self.official_value} nhưng manifest vẫn ghi "
                    f"\"{self.manifest_value}\"")
        return f"{self.doc_id}: {self.field} \"{self.manifest_value or '-'}\" -> \"{self.official_value or '-'}\""


def official_fields(html: str) -> dict[str, str]:
    """Thuộc tính chính thức từ trang vbpl.vn: status, effective_date, expiry_date, updated (chuỗi rỗng nếu thiếu)."""
    from core.ingest import vbpl

    if not vbpl.is_next_flight(html):
        return {}
    meta = vbpl.metadata(vbpl.decode_flight(html))
    if not meta:
        return {}
    status = ((meta.get("effStatus") or {}).get("name") or "").strip()
    status = VBPL_STATUS_ALIASES.get(status, status)
    return {
        "status": status if status in STATUS_VALUES else "",
        "effective_date": (meta.get("effFrom") or "")[:10],
        "expiry_date": (meta.get("effTo") or "")[:10],
        "updated": (meta.get("updatedDate") or "")[:19],
    }


def check_entry(entry: dict, official: dict[str, str], today: date) -> list[SourceChange]:
    out: list[SourceChange] = []
    doc_id, url = entry.get("doc_id", "?"), entry.get("fetch_url") or entry.get("source_url", "")
    if official:
        seen = entry.get("vbpl_status") or entry.get("status") or ""
        if official.get("status") and official["status"] != seen:
            out.append(SourceChange(doc_id, "status", seen, official["status"], url))
        for f in ("effective_date", "expiry_date"):
            seen = entry.get(f"vbpl_{f}") or entry.get(f) or ""
            if official.get(f) and official[f] != seen:
                out.append(SourceChange(doc_id, f, seen, official[f], url))
    eff = entry.get("effective_date") or ""
    if entry.get("status") == ValidityStatus.CHUA_CO_HIEU_LUC.value and eff and date.fromisoformat(eff) <= today:
        out.append(SourceChange(doc_id, "effective_date_passed", entry["status"], eff, url))
    return out


def check_sources(manifest: Path, today: date) -> list[SourceChange]:
    from core.ingest.crawl import dest_for, manifest_entries

    changes: list[SourceChange] = []
    for entry in manifest_entries(manifest):
        official: dict[str, str] = {}
        if entry.get("fetch_url", "").startswith("https://vbpl.vn/"):
            path = dest_for(entry, manifest)
            if path.exists():
                official = official_fields(path.read_text(encoding="utf-8", errors="replace"))
        changes.extend(check_entry(entry, official, today))
    return changes


def _number_token(doc_id: str) -> str:
    """'41/2024/QH15' -> '41-2024-qh15'; '158/2025/NĐ-CP' -> '158-2025-nd-cp' (dạng trong slug vbpl.vn)."""
    t = doc_id.lower().replace("đ", "d").replace("/", "-")
    return re.sub(r"[^0-9a-z-]+", "-", t).strip("-")


def _vbpl_id(url: str) -> str:
    return url.rstrip("/").rsplit("--", 1)[-1] if "--" in url else url


_NUM = r"\d+-\d{4}-(?:qh\d+|ubtvqh\d+|nd-cp|nq-cp|qd-ttg|tt-[a-z]+|ttlt-[a-z-]+?)"
RE_LEAD_NUM = re.compile(rf"^(?:nghi-dinh|thong-tu|quyet-dinh|nghi-quyet|thong-tu-lien-tich)(?:-so)?-({_NUM})(?=-|$)")
RE_SO_NUM = re.compile(rf"(?:^|-)so-({_NUM})(?=-|$)")


def own_number(slug: str) -> str:
    """Số hiệu của chính văn bản trong slug vbpl.vn: văn bản dưới luật có số ngay sau tên loại; luật (kể cả luật
    sửa nhiều luật, slug nhắc số hiệu các luật bị sửa) có số hiệu của mình ở lần "so-..." cuối cùng."""
    if m := RE_LEAD_NUM.match(slug):
        return m.group(1)
    found = RE_SO_NUM.findall(slug)
    return found[-1] if found else ""


def discover_candidates(sitemap_urls: list[str], entries: list[dict]) -> list[dict]:
    """Văn bản trong sitemap chưa có trong manifest, có slug nhắc tới số hiệu của văn bản trong manifest."""
    known_ids = {_vbpl_id(u) for e in entries for u in (e.get("fetch_url"), e.get("source_url")) if u}
    known_tokens = {_number_token(e["doc_id"]) for e in entries if e.get("doc_id")}
    tokens = {t: e["doc_id"] for e in entries if e.get("doc_id") for t in [_number_token(e["doc_id"])]}
    out: dict[str, dict] = {}
    for url in sitemap_urls:
        if "/van-ban/chi-tiet/" not in url or _vbpl_id(url) in known_ids:
            continue
        slug = url.split("/van-ban/chi-tiet/", 1)[1].rsplit("--", 1)[0]
        if slug.startswith("van-ban-hop-nhat"):
            continue  # VBHN chỉ để đối chiếu, không nạp
        own = own_number(slug)
        if own and own in known_tokens:
            continue  # cùng số hiệu với văn bản đã có (trang trùng / bản dịch)
        refs = sorted({doc for tok, doc in tokens.items() if re.search(rf"(?:^|-){re.escape(tok)}(?:-|$)", slug)
                       and tok != own})
        if refs:
            out[url] = {"url": url, "number_in_slug": own, "mentions": refs}
    return sorted(out.values(), key=lambda c: c["url"])


def fetch_sitemap_urls(crawler, cache_dir: Path) -> list[str]:
    urls: list[str] = []
    for sm in SITEMAPS:
        dest = cache_dir / "_sitemap" / sm.rsplit("/", 1)[-1]
        try:
            crawler.fetch(sm, dest)
        except Exception as e:  # noqa: BLE001 - sitemap lỗi không được làm hỏng cả job
            log.error("không tải được sitemap %s: %s", sm, e)
            continue
        urls += re.findall(r"<loc>([^<]+)</loc>", dest.read_text(encoding="utf-8"))
    return urls


def apply_changes(manifest: Path, changes: list[SourceChange], today: date) -> list[str]:
    """Ghi thay đổi vào manifest (giữ nguyên thứ tự, comment). Trả về các doc_id đã sửa."""
    by_doc: dict[str, list[SourceChange]] = {}
    for c in changes:
        by_doc.setdefault(c.doc_id, []).append(c)
    lines, touched = [], []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            lines.append(line)
            continue
        entry = json.loads(line)
        mine = by_doc.get(entry.get("doc_id", ""))
        if not mine:
            lines.append(line)
            continue
        for c in mine:
            if c.field == "status":
                entry["status"] = entry["vbpl_status"] = c.official_value
            elif c.field in ("effective_date", "expiry_date"):
                entry[c.field] = entry[f"vbpl_{c.field}"] = c.official_value
            elif c.field == "effective_date_passed" and not any(x.field == "status" for x in mine):
                # tới ngày hiệu lực: coi là còn hiệu lực (cần người rà soát) để không báo lại mỗi ngày;
                # vbpl_status giữ giá trị cũ nên khi vbpl.vn cập nhật trạng thái vẫn được báo.
                entry.setdefault("vbpl_status", entry["status"])
                entry["status"] = ValidityStatus.CON_HIEU_LUC.value
        entry["needs_review"] = True
        note = f"[{today.isoformat()} tự động] " + "; ".join(c.describe() for c in mine)
        entry["notes"] = (entry.get("notes", "") + " " + note).strip()
        if mine[0].source_url and mine[0].source_url not in entry.get("verified_from", []):
            entry.setdefault("verified_from", []).append(mine[0].source_url)
        lines.append(json.dumps(entry, ensure_ascii=False))
        touched.append(entry["doc_id"])
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return touched


def summary_dict(diff: CorpusDiff, new: Corpus | None, changes: list[SourceChange], candidates: list[dict],
                 crawled_changed: list[str], today: date) -> dict:
    return {
        "date": today.isoformat(),
        "corpus": None if new is None else {"docs": len(new.docs), "chunks": len(new.chunks), "edges": len(new.edges),
                                            "uncertain_edges": len(new.uncertain_edges)},
        "diff": {**asdict(diff), "empty": diff.empty},
        "source_changes": [asdict(c) for c in changes],
        "new_document_candidates": candidates,
        "recrawled_changed_files": crawled_changed,
    }


def summary_markdown(s: dict) -> str:
    d = s["diff"]
    out = [f"## Cập nhật corpus {s['date']}", ""]
    if s["corpus"]:
        c = s["corpus"]
        out.append(f"Corpus: {c['docs']} văn bản, {c['chunks']} chunk, {c['edges']} cạnh "
                   f"({c['uncertain_edges']} chờ xác nhận).")
    out += ["", "### Thay đổi trạng thái theo nguồn chính thức (vbpl.vn)", ""]
    out += [f"- {SourceChange(**c).describe()} ([nguồn]({c['source_url']}))" for c in s["source_changes"]] or ["- Không có"]
    out += ["", "### Văn bản mới có thể liên quan (chưa nạp, cần người xác minh)", ""]
    out += [f"- {c['url']} (nhắc tới {', '.join(c['mentions'])})" for c in s["new_document_candidates"][:50]] \
        or ["- Không có"]
    if len(s["new_document_candidates"]) > 50:
        out.append(f"- ... và {len(s['new_document_candidates']) - 50} văn bản khác (xem summary JSON)")
    out += ["", "### Diff corpus", "",
            f"- Văn bản mới: {', '.join(d['added_docs']) or '-'}",
            f"- Văn bản bị gỡ: {', '.join(d['removed_docs']) or '-'}",
            f"- Văn bản bị ảnh hưởng: {', '.join(d['changed_docs'][:40]) or '-'}",
            (f"- Chunk: +{d['added_chunks']} / -{d['removed_chunks']} / ~{d['modified_chunks']}; "
            f"cạnh: +{d['edges_added']} / -{d['edges_removed']}"),
            f"- File nguồn tải lại có thay đổi: {', '.join(s['recrawled_changed_files']) or '-'}",
            "", "> Dữ liệu pháp lý: cần người có chuyên môn rà soát trước khi merge. Không tự merge."]
    return "\n".join(out) + "\n"


def append_changelog(path: Path, s: dict, touched: list[str]) -> None:
    head = "# Nhật ký thay đổi corpus\n\nMỗi mục do `core/ingest/update_job.py --apply-manifest` sinh ra; cần người rà soát.\n"
    old = path.read_text(encoding="utf-8") if path.exists() else head
    if not old.startswith("# "):
        old = head + old
    title, _, rest = old.partition("\n\n")
    entry = [f"## {s['date']}", ""]
    entry += [f"- {SourceChange(**c).describe()}" for c in s["source_changes"] if c["doc_id"] in touched]
    if s["new_document_candidates"]:
        entry.append(f"- {len(s['new_document_candidates'])} văn bản mới có thể liên quan (xem thân PR)")
    path.write_text(title + "\n\n" + "\n".join(entry) + "\n\n" + rest.lstrip("\n"), encoding="utf-8")


def run(manifest: Path, corpus_path: Path, *, crawl: bool = True, confirm: bool = False, dry_run: bool = False,
        database_url: str = "", redis_url: str = "", check: bool = False, discover: bool = False,
        apply_manifest: bool = False, summary_json: Path | None = None, summary_md: Path | None = None,
        changelog: Path | None = None, today: date | None = None, crawler=None) -> CorpusDiff:
    from core.ingest.cli import build_corpus
    from core.ingest.crawl import RAW_DIR, Crawler, crawl_manifest, manifest_entries

    today = today or date.today()
    old = Corpus.load(corpus_path) if corpus_path.exists() else None
    changed_files: list[str] = []
    if crawl or discover:
        crawler = crawler or Crawler(timeout=90.0)
    if crawl:
        res = crawl_manifest(manifest, crawler)
        changed_files = sorted(r.path.name for r in res if r.changed)
        log.info("crawl: %d file, %d thay đổi", len(res), len(changed_files))
    changes = check_sources(manifest, today) if check else []
    candidates = discover_candidates(fetch_sitemap_urls(crawler, RAW_DIR), manifest_entries(manifest)) \
        if discover else []
    touched: list[str] = []
    if apply_manifest and changes and not dry_run:
        touched = apply_changes(manifest, changes, today)  # dựng corpus từ manifest đã cập nhật
    new = build_corpus(manifest)
    if confirm:
        from core.graph.llm_confirm import confirm_edges

        confirm_edges(new)
    diff = diff_corpora(old, new)
    print(summary(diff, new))
    for c in changes:
        print("Nguồn:", c.describe())
    if candidates:
        print(f"Văn bản mới có thể liên quan: {len(candidates)}")
    sdict = summary_dict(diff, new, changes, candidates, changed_files, today)
    if summary_json:
        summary_json.parent.mkdir(parents=True, exist_ok=True)
        summary_json.write_text(json.dumps(sdict, ensure_ascii=False, indent=1), encoding="utf-8")
    if summary_md:
        summary_md.parent.mkdir(parents=True, exist_ok=True)
        summary_md.write_text(summary_markdown(sdict), encoding="utf-8")
    if changelog and touched and not dry_run:
        append_changelog(changelog, sdict, touched)
    if dry_run:
        return diff
    corpus_path.parent.mkdir(parents=True, exist_ok=True)
    new.save(corpus_path)
    if database_url:
        from core.store.neo4j_graph import load_graph
        from core.store.postgres import delete_documents, load_corpus_to_postgres

        async def pg():
            stats = await load_corpus_to_postgres(new, database_url)
            removed = await delete_documents(database_url, diff.removed_docs)
            return stats, removed, await load_graph(new, database_url)

        stats, removed, graph = asyncio.run(pg())
        print(f"Postgres: {stats}, xóa {removed} văn bản; Neo4j: {graph}")
    if redis_url and not diff.empty:
        import redis

        r = redis.Redis.from_url(redis_url)
        try:
            n = notify_redis(diff, r)
        finally:
            r.close()
        print(f"Redis: đã báo {RELOAD_CHANNEL} ({n} subscriber)")
    return diff


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default="data/manifest.jsonl", type=Path)
    ap.add_argument("--corpus", default=os.getenv("CORPUS_PATH", "data/corpus.json"), type=Path)
    ap.add_argument("--no-crawl", action="store_true", help="bỏ qua bước tải lại (dùng file đã có)")
    ap.add_argument("--confirm-edges", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="chỉ in thay đổi, không ghi gì")
    ap.add_argument("--check-sources", action="store_true", help="so thuộc tính hiệu lực trên vbpl.vn với manifest")
    ap.add_argument("--discover", action="store_true", help="tìm văn bản mới liên quan trong sitemap vbpl.vn")
    ap.add_argument("--apply-manifest", action="store_true", help="ghi thay đổi trạng thái vào manifest + changelog")
    ap.add_argument("--summary-json", type=Path)
    ap.add_argument("--summary-md", type=Path)
    ap.add_argument("--changelog", type=Path, default=Path("data/CHANGELOG_CORPUS.md"))
    ap.add_argument("--today", type=date.fromisoformat, default=None)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    run(args.manifest, args.corpus, crawl=not args.no_crawl, confirm=args.confirm_edges, dry_run=args.dry_run,
        database_url=os.getenv("DATABASE_URL", ""), redis_url=os.getenv("REDIS_URL", ""),
        check=args.check_sources, discover=args.discover, apply_manifest=args.apply_manifest,
        summary_json=args.summary_json, summary_md=args.summary_md, changelog=args.changelog, today=args.today)


if __name__ == "__main__":
    main()
