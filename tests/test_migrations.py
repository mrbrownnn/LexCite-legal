"""Quy ước đánh số migration: xem db/migrations/README.md."""
from __future__ import annotations

import re
from collections import defaultdict

from apps.api.migrate import MIGRATIONS_DIR

NAME = re.compile(r"^(\d{3})_[a-z0-9_]+\.sql$")
# Cặp trùng tiền tố đã áp dụng ở môi trường thật, giữ nguyên tên.
ALLOWED_DUPLICATES = {"005": {"005_injection_score.sql", "005_rag_traces.sql"}}


def _files() -> list[str]:
    return sorted(p.name for p in MIGRATIONS_DIR.glob("*.sql"))


def test_migration_names_follow_convention():
    bad = [f for f in _files() if not NAME.match(f)]
    assert not bad, f"tên migration sai quy ước NNN_snake_case.sql: {bad}"


def test_no_new_duplicate_prefix():
    by_prefix: dict[str, set[str]] = defaultdict(set)
    for f in _files():
        m = NAME.match(f)
        if m:
            by_prefix[m.group(1)].add(f)
    dupes = {p: fs for p, fs in by_prefix.items() if len(fs) > 1 and fs != ALLOWED_DUPLICATES.get(p)}
    assert not dupes, f"trùng tiền tố migration, đổi số file mới: {dupes}"
