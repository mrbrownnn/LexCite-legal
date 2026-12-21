"""Xuất eval_candidates (câu trả lời bị người dùng chấm 👎, quản trị viên đã đẩy sang eval) thành bản nháp JSONL
để duyệt tay rồi chép sang bộ golden.

    python -m eval.export_candidates [--status new] [--out eval/datasets/feedback.draft.jsonl] [--mark-added]
    make eval-candidates

Mỗi dòng theo định dạng golden (id, type, question, relevant, answer_keywords) với relevant/answer_keywords để trống
cho người duyệt điền, kèm bad_answer / note / created_at làm ngữ cảnh. Dòng đã có trong file (cùng id) được giữ
nguyên (không ghi đè phần đã duyệt). Câu hỏi và câu trả lời được che email / số điện thoại / CCCD; file nháp nằm
trong .gitignore vì vẫn có thể chứa dữ liệu người dùng: chỉ chép câu hỏi đã duyệt, đã làm sạch sang golden.
--mark-added: đổi trạng thái các mục đã xuất sang 'added' (lần sau không xuất lại với --status new).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from apps.api.pii import mask_pii

DEFAULT_OUT = Path(__file__).parent / "datasets" / "feedback.draft.jsonl"
MAX_ANSWER_CHARS = 2000


def candidate_id(uuid_str: str) -> str:
    return "fb-" + uuid_str.replace("-", "")[:12]


def to_draft(row: dict) -> dict:
    created = row.get("created_at")
    return {
        "id": candidate_id(str(row["id"])),
        "type": "single",
        "question": mask_pii((row.get("question") or "").strip()),
        "relevant": [],
        "answer_keywords": [],
        "source": "feedback",
        "note": mask_pii(row.get("note") or ""),
        "bad_answer": mask_pii((row.get("answer") or "")[:MAX_ANSWER_CHARS]),
        "created_at": created.isoformat() if hasattr(created, "isoformat") else created,
        "review_status": "todo",
    }


def merge(existing: list[dict], rows: list[dict]) -> tuple[list[dict], int]:
    """Giữ dòng đã có (theo id), thêm dòng mới có câu hỏi không rỗng và không trùng câu hỏi. -> (dòng, số dòng mới)."""
    out = list(existing)
    ids = {r["id"] for r in existing}
    questions = {r.get("question", "").strip().lower() for r in existing}
    added = 0
    for row in rows:
        d = to_draft(row)
        q = d["question"].lower()
        if not q or d["id"] in ids or q in questions:
            continue
        out.append(d)
        ids.add(d["id"])
        questions.add(q)
        added += 1
    return out, added


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


async def fetch(dsn: str, status: str) -> list[dict]:
    import asyncpg

    conn = await asyncpg.connect(dsn)
    try:
        rows = await conn.fetch("SELECT id, question, answer, note, status, created_at FROM eval_candidates "
                                "WHERE ($1 = '' OR status = $1) ORDER BY created_at", status)
        return [dict(r) for r in rows]
    finally:
        await conn.close()


async def mark_added(dsn: str, ids: list) -> None:
    import asyncpg

    conn = await asyncpg.connect(dsn)
    try:
        await conn.execute("UPDATE eval_candidates SET status = 'added' WHERE id = ANY($1::uuid[]) AND status = 'new'",
                           ids)
    finally:
        await conn.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--status", default="new", help="lọc theo trạng thái (new | added | dismissed; rỗng = tất cả)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--mark-added", action="store_true")
    ap.add_argument("--database-url", default=os.getenv("DATABASE_URL", ""))
    args = ap.parse_args(argv)
    if not args.database_url:
        print("Thiếu DATABASE_URL.", file=sys.stderr)
        return 2
    rows = asyncio.run(fetch(args.database_url, args.status))
    merged, added = merge(read_jsonl(args.out), rows)
    write_jsonl(args.out, merged)
    print(f"{added} mục mới, tổng {len(merged)} trong {args.out}")
    if args.mark_added and rows:
        asyncio.run(mark_added(args.database_url, [r["id"] for r in rows]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
