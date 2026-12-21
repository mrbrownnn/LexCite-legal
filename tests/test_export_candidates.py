"""C5: xuất eval_candidates thành bản nháp JSONL."""
from datetime import UTC, datetime

from eval.export_candidates import main, merge, read_jsonl, to_draft, write_jsonl

ROW = {"id": "0b6f8c1e-1111-2222-3333-444455556666", "question": " Nghỉ việc báo trước mấy ngày? gọi 0912345678 ",
       "answer": "Sai rồi", "note": "thiếu căn cứ, mail a@b.vn", "created_at": datetime(2026, 12, 1, tzinfo=UTC)}


def test_to_draft_golden_shape_and_pii():
    d = to_draft(ROW)
    assert d["id"] == "fb-0b6f8c1e1111"
    assert d["relevant"] == [] and d["answer_keywords"] == [] and d["type"] == "single"
    assert "0912345678" not in d["question"] and "a@b.vn" not in d["note"]
    assert d["question"].startswith("Nghỉ việc") and d["created_at"].startswith("2026-12-01")


def test_merge_keeps_reviewed_rows_and_dedups(tmp_path):
    reviewed = to_draft(ROW) | {"relevant": ["45/2019/QH14:D35:K1"], "review_status": "done"}
    dup_q = ROW | {"id": "99999999-0000-0000-0000-000000000000"}
    empty = ROW | {"id": "88888888-0000-0000-0000-000000000000", "question": "  "}
    new = ROW | {"id": "77777777-0000-0000-0000-000000000000", "question": "Câu khác?"}
    rows, added = merge([reviewed], [ROW, dup_q, empty, new])
    assert added == 1 and rows[0] == reviewed and rows[1]["question"] == "Câu khác?"
    p = tmp_path / "x.jsonl"
    write_jsonl(p, rows)
    assert read_jsonl(p) == rows


def test_requires_database_url(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert main(["--out", str(tmp_path / "o.jsonl")]) == 2
