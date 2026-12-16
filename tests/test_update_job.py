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
