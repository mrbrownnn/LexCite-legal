import json
from pathlib import Path

from core.corpus import Corpus
from core.ingest.metadata import extract_metadata
from core.ingest.update_job import CHANGED_KEY, RELOAD_CHANNEL, diff_corpora, notify_redis, run, summary

FIX = Path(__file__).parent / "fixtures"
BASE, AMEND = "01/2090/QH99", "02/2094/QH99"


def build(names: list[tuple[str, str]]) -> Corpus:
    c = Corpus()
    for fname, title in names:
        text = (FIX / fname).read_text(encoding="utf-8")
        c.add_document(extract_metadata(text, title=title, legal_field="mau"), text)
    c.build_graph()
    return c


BASE_DOC = ("synthetic_base.txt", "Luật Mẫu thử nghiệm")
AMEND_DOC = ("synthetic_amend.txt", "Luật sửa đổi, bổ sung một số điều của Luật Mẫu thử nghiệm")


class FakeRedis:
    def __init__(self):
        self.sets, self.published, self.ttl = {}, [], {}

    def sadd(self, key, *vals):
        self.sets.setdefault(key, set()).update(vals)

    def expire(self, key, s):
        self.ttl[key] = s

    def publish(self, ch, msg):
        self.published.append((ch, msg))
        return 1


def test_diff_amendment_added():
    old, new = build([BASE_DOC]), build([BASE_DOC, AMEND_DOC])
    d = diff_corpora(old, new)
    assert d.added_docs == [AMEND] and not d.removed_docs
    assert BASE in d.changed_docs and AMEND in d.changed_docs
    assert f"{BASE}:D2:K1" in d.changed_provisions   # phiên bản cũ bị đóng, phiên bản mới mở
    assert f"{BASE}:D3" in d.changed_provisions      # bị bãi bỏ
    assert f"{BASE}:D2:K2" not in d.changed_provisions
    assert d.edges_added >= 2 and d.modified_chunks >= 2
    assert "Văn bản mới: " + AMEND in summary(d, new)

    back = diff_corpora(new, old)
    assert back.removed_docs == [AMEND] and f"{BASE}:D2:K1" in back.changed_provisions


def test_diff_no_change_and_first_run():
    a, b = build([BASE_DOC]), build([BASE_DOC])
    assert diff_corpora(a, b).empty
    first = diff_corpora(None, a)
    assert first.added_docs == [BASE] and first.added_chunks == len(a.chunks)


def test_notify_redis():
    r = FakeRedis()
    d = diff_corpora(build([BASE_DOC]), build([BASE_DOC, AMEND_DOC]))
    assert notify_redis(d, r) == 1
    assert r.sets[CHANGED_KEY] == set(d.changed_docs) and r.ttl[CHANGED_KEY] > 0
    ch, msg = r.published[0]
    assert ch == RELOAD_CHANNEL and json.loads(msg)["provision_ids"] == d.changed_provisions
    empty = FakeRedis()
    assert notify_redis(diff_corpora(build([BASE_DOC]), build([BASE_DOC])), empty) == 0 and not empty.published


def test_run_offline(tmp_path, capsys):
    m = tmp_path / "manifest.jsonl"
    m.write_text(json.dumps({"path": str(FIX / "synthetic_base.txt"), "title": "Luật Mẫu thử nghiệm"}) + "\n",
                 encoding="utf-8")
    out = tmp_path / "corpus.json"
    d1 = run(m, out, crawl=False)
    assert d1.added_docs == [BASE] and out.exists()
    d2 = run(m, out, crawl=False)
    assert d2.empty
    assert "Văn bản mới: -" in capsys.readouterr().out


# ------------------------------------------------------------------ kiểm tra nguồn chính thức


def _vbpl_page(status: str, eff_from: str, eff_to: str | None = None) -> str:
    doc = {"docNum": "41/2024/QH15", "effFrom": f"{eff_from}T00:00:00", "effStatus": {"name": status},
           "updatedDate": "2026-12-14T09:45:59"}
    if eff_to:
        doc["effTo"] = f"{eff_to}T00:00:00"
    row = "5:" + json.dumps({"initialDoc": doc}, ensure_ascii=False, separators=(",", ":")) + "\n"
    return f"<html><script>self.__next_f.push({json.dumps([1, row], ensure_ascii=False)})</script></html>"


def test_official_fields_and_check_entry():
    from datetime import date

    from core.ingest.update_job import check_entry, official_fields

    off = official_fields(_vbpl_page("Hết hiệu lực toàn bộ", "2025-07-01", "2027-03-01"))
    assert off["status"] == "Hết hiệu lực" and off["expiry_date"] == "2027-03-01"
    entry = {"doc_id": "41/2024/QH15", "status": "Hết hiệu lực một phần", "effective_date": "2025-07-01",
             "fetch_url": "https://vbpl.vn/van-ban/chi-tiet/x--1"}
    ch = check_entry(entry, off, date(2026, 12, 18))
    assert {(c.field, c.official_value) for c in ch} == {("status", "Hết hiệu lực"), ("expiry_date", "2027-03-01")}
    # đã ghi nhận lệch có chủ đích (vbpl_status) -> không báo lại
    same = official_fields(_vbpl_page("Hết hiệu lực một phần", "2025-07-01"))
    assert check_entry({**entry, "status": "Còn hiệu lực", "vbpl_status": "Hết hiệu lực một phần"}, same,
                       date(2026, 12, 18)) == []
    # văn bản chưa có hiệu lực đã tới ngày hiệu lực
    pending = {"doc_id": "399/2026/NĐ-CP", "status": "Chưa có hiệu lực", "effective_date": "2027-01-01"}
    assert check_entry(pending, {}, date(2026, 12, 18)) == []
    assert [c.field for c in check_entry(pending, {}, date(2027, 1, 2))] == ["effective_date_passed"]


def test_discover_candidates_from_sitemap():
    from core.ingest.update_job import discover_candidates

    base = "https://vbpl.vn/van-ban/chi-tiet/"
    entries = [{"doc_id": "41/2024/QH15", "fetch_url": base + "luat-bao-hiem-xa-hoi-so-41-2024-qh15--175027"},
               {"doc_id": "168/2025/NĐ-CP"}]
    urls = [
        base + "luat-bao-hiem-xa-hoi-so-41-2024-qh15--175027",                                  # đã có
        base + "luat-sua-doi-bo-sung-mot-so-dieu-cua-luat-bao-hiem-xa-hoi-so-53-2026-qh16--72a3",   # mới, sửa 41/2024? (slug không nhắc số)
        base + "nghi-dinh-so-296-2026-nd-cp-sua-doi-bo-sung-mot-so-dieu-cua-nghi-dinh-so-168-2025-nd-cp-ngay--7c5f",
        base + "van-ban-hop-nhat-so-19-vbhn-vpqh-2026-hop-nhat-luat-bao-hiem-xa-hoi-so-41-2024-qh15--ff9c",  # VBHN
        base + "nghi-quyet-so-78-2025-ubtvqh15-ve-viec-ghi-nhan-thoi-gian-truoc-ngay-luat-so-41-2024-qh15--1869",
        base + "luat-bao-hiem-xa-hoi-so-41-2024-qh15--999999",                                   # trùng số hiệu
    ]
    got = {c["number_in_slug"]: c["mentions"] for c in discover_candidates(urls, entries)}
    assert got == {"296-2026-nd-cp": ["168/2025/NĐ-CP"], "78-2025-ubtvqh15": ["41/2024/QH15"]}


def test_apply_changes_summary_and_changelog(tmp_path):
    from datetime import date

    from core.ingest.update_job import (
        SourceChange,
        append_changelog,
        apply_changes,
        summary_dict,
        summary_markdown,
    )

    m = tmp_path / "manifest.jsonl"
    m.write_text("# comment\n" + json.dumps({"doc_id": "A/1", "status": "Còn hiệu lực"}, ensure_ascii=False) + "\n"
                 + json.dumps({"doc_id": "B/2", "status": "Còn hiệu lực"}, ensure_ascii=False) + "\n", encoding="utf-8")
    ch = [SourceChange("A/1", "status", "Còn hiệu lực", "Hết hiệu lực", "https://vbpl.vn/van-ban/chi-tiet/a--1")]
    today = date(2026, 12, 18)
    assert apply_changes(m, ch, today) == ["A/1"]
    lines = m.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# comment"
    a, b = json.loads(lines[1]), json.loads(lines[2])
    assert a["status"] == a["vbpl_status"] == "Hết hiệu lực" and a["needs_review"] is True
    assert a["verified_from"] == ["https://vbpl.vn/van-ban/chi-tiet/a--1"] and "2026-12-18" in a["notes"]
    assert b == {"doc_id": "B/2", "status": "Còn hiệu lực"}

    s = summary_dict(diff_corpora(None, build([BASE_DOC])), None, ch, [], ["a.html"], today)
    json.dumps(s)  # máy đọc được
    md = summary_markdown(s)
    assert "A/1: status" in md and "Không tự merge" in md
    log = tmp_path / "CHANGELOG.md"
    append_changelog(log, s, ["A/1"])
    append_changelog(log, {**s, "date": "2026-12-19"}, ["A/1"])
    text = log.read_text(encoding="utf-8")
    assert text.startswith("# Nhật ký") and text.index("## 2026-12-19") < text.index("## 2026-12-18")


def test_apply_effective_date_passed_sets_in_force_once(tmp_path):
    from datetime import date

    from core.ingest.update_job import apply_changes, check_sources

    m = tmp_path / "manifest.jsonl"
    m.write_text(json.dumps({"doc_id": "399/2026/NĐ-CP", "status": "Chưa có hiệu lực",
                             "effective_date": "2027-01-01"}, ensure_ascii=False) + "\n", encoding="utf-8")
    day = date(2027, 1, 2)
    ch = check_sources(m, day)
    assert [c.field for c in ch] == ["effective_date_passed"]
    apply_changes(m, ch, day)
    e = json.loads(m.read_text(encoding="utf-8"))
    assert e["status"] == "Còn hiệu lực" and e["vbpl_status"] == "Chưa có hiệu lực" and e["needs_review"]
    assert check_sources(m, day) == []
