"""Bộ so sánh LexCite với model không tìm kiếm: phần chấm máy và chọn mẫu (không gọi API)."""
import json
from datetime import date

from eval.compare_api import (
    SELECTION,
    bootstrap_diff,
    citation_status,
    cite_to_pid,
    clean_answer,
    items,
    parse_citations,
    reference_text,
    report,
    score,
    stratified,
)

TODAY = date(2026, 12, 25)


def test_parse_citations_splits_answer_and_tolerates_bad_json():
    ans, cites = parse_citations('45 ngày.\n\nCITATIONS: [{"doc": "45/2019/QH14", "article": "35", "clause": "1", "point": "a"}]')
    assert ans == "45 ngày." and cites[0]["article"] == "35"
    assert parse_citations("45 ngày.\nCITATIONS: [oops") == ("45 ngày.", [])
    assert parse_citations("Không có dòng trích dẫn") == ("Không có dòng trích dẫn", [])


def test_cite_to_pid_accepts_numbers_and_names(corpus):
    assert cite_to_pid({"doc": "Bộ luật số 45/2019/QH14", "article": "Điều 35", "clause": "1", "point": "điểm a"},
                       corpus) == "45/2019/QH14:D35:K1:a"
    assert cite_to_pid({"doc": "Bộ luật Lao động", "article": 35}, corpus) == "45/2019/QH14:D35"
    assert cite_to_pid({"doc": "Luật Không Có", "article": "1"}, corpus) == "ext/Luật Không Có:D1"
    assert cite_to_pid({"doc": "45/2019/QH14", "article": ""}, corpus) is None


def test_same_citation_scores_the_same_for_every_system(corpus):
    item = {"relevant": ["45/2019/QH14:D35:K1:a"], "answer_keywords": ["45 ngày"]}
    s = score({"answer": "Báo trước 45 ngày", "citations": ["45/2019/QH14:D35:K1"]}, item, corpus, TODAY)
    assert s["provision_recall"] == s["article_recall"] == s["keyword_hit"] == 1 and not s["bad_citation"]
    s = score({"answer": "30 ngày", "citations": ["45/2019/QH14:D9999"]}, item, corpus, TODAY)
    assert s["article_recall"] == s["keyword_hit"] == 0 and s["bad_citation"]


def test_citation_to_a_document_outside_the_corpus_is_not_counted_as_wrong(corpus):
    assert citation_status("1/1999/QH10:D1", corpus, TODAY) == "unknown"


def test_reference_falls_back_to_the_chunk_that_contains_the_point(corpus):
    assert "45 ngày" in reference_text({"relevant": ["45/2019/QH14:D35:K1:a"]}, corpus, TODAY)


def test_clean_answer_hides_which_system_wrote_it():
    assert clean_answer("Báo trước 45 ngày [1][2]. ⚠️(chưa kiểm chứng)") == "Báo trước 45 ngày."


def test_selection_is_fixed_and_known():
    pool = items()
    ids = json.loads(SELECTION.read_text(encoding="utf-8"))["ids"]
    assert len(ids) == len(set(ids)) and set(ids) <= set(pool)
    assert any(not pool[i]["answerable"] for i in ids)
    rows = [x for x in pool.values() if x["answerable"]]
    assert stratified(rows, 10) == stratified(rows[::-1], 10)


def test_bootstrap_and_report_compare_only_complete_pairs():
    assert bootstrap_diff([1, 1, 1], [0, 0, 0]) == (1, 1)
    base = {"lang": "vi", "answerable": True, "cost_usd": 0.01, "latency_ms": 1000, "answer": "x"}
    sc = {"provision_recall": 1, "article_recall": 1, "citation_precision": 1, "bad_citation": False, "keyword_hit": 1}
    rows = [{**base, "id": i, "system": s, "score": sc, "judge": {"correctness": c, "contradiction": False}}
            for i, s, c in (("a", "lexcite", 2), ("a", "plain_small", 0), ("b", "lexcite", 2))]
    data = {"rows": rows, "models": {"plain_small": "m", "plain_large": "l", "judge": "j"}, "today": "2026-12-25",
                   "corpus": {"docs": 1, "chunks": 1}, "spent_usd": 0, "spent_by": {}, "skipped": ["b/plain_small"],
                   "failed": []}
    text = report(data)
    assert "Tất cả: 1 câu có đáp án" in text and "| 1.000 | 0.000 | +1.000" in text
    assert "+1.000" not in report(data, exclude=("a",))
