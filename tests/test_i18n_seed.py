"""Kiểm tra chặt bản dịch giao diện (không cần DB).

- db/seed/ui_messages.json: hai ngôn ngữ cùng tập key, cùng tập {placeholder}, không giá trị rỗng.
- Mọi key được dùng trong code (t("...") ở apps/web/src, chuỗi "err.*"/"email.*"... ở apps/api) phải có trong seed,
  và mọi key trong seed phải được dùng ở đâu đó (không để key mồ côi).
- Bản sao seed đóng gói trong web (apps/web/src/lib/i18n/catalog.gen.json) phải trùng seed: chạy `npm run i18n:types`.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from apps.api.i18n import LOCALES, SEED_PATH, load_seed, placeholders, validate_seed

ROOT = Path(__file__).resolve().parents[1]
WEB_SRC = ROOT / "apps" / "web" / "src"
API_SRC = ROOT / "apps" / "api"
GENERATED = WEB_SRC / "lib" / "i18n" / "catalog.gen.json"
KEYS_TS = WEB_SRC / "lib" / "i18n" / "keys.gen.ts"

T_CALL = re.compile(r"""\bt\(\s*["'`]([^"'`$]+)["'`]""")
LITERAL = re.compile(r"""["'`]([a-z][a-zA-Z0-9_]*(?:\.[a-zA-Z0-9_]+)+)["'`]""")
DYNAMIC_T = re.compile(r"""\bt\(\s*`[^`]*\$\{""")


def _namespaces(seed) -> set[str]:
    return {k.split(".", 1)[0] for k in seed}


def _files(root: Path, exts: tuple[str, ...]):
    for p in root.rglob("*"):
        if p.suffix in exts and "node_modules" not in p.parts and "__pycache__" not in p.parts \
                and not p.name.endswith(".gen.ts") and p.name != "catalog.gen.json":
            yield p


def _used_keys(seed) -> tuple[dict[str, set[str]], set[str], list[str]]:
    """-> (key -> các file dùng, key gọi qua t(), lời gọi t() động)."""
    ns = _namespaces(seed)
    used: dict[str, set[str]] = {}
    t_keys: set[str] = set()
    dynamic: list[str] = []
    for p in list(_files(WEB_SRC, (".ts", ".tsx"))) + list(_files(API_SRC, (".py",))):
        text = p.read_text(encoding="utf-8")
        rel = str(p.relative_to(ROOT))
        for m in T_CALL.finditer(text):
            t_keys.add(m.group(1))
            used.setdefault(m.group(1), set()).add(rel)
        for m in LITERAL.finditer(text):
            if m.group(1).split(".", 1)[0] in ns:
                used.setdefault(m.group(1), set()).add(rel)
        dynamic += [f"{rel}: {m.group(0)}" for m in DYNAMIC_T.finditer(text)]
    return used, t_keys, dynamic


def test_seed_is_consistent():
    seed = load_seed()
    assert seed, "seed rỗng"
    assert validate_seed(seed) == []
    # Không có key trùng sau khi chuẩn hóa (JSON trùng key bị ghi đè im lặng)
    raw = json.loads(SEED_PATH.read_text(encoding="utf-8"), object_pairs_hook=lambda pairs: pairs)
    keys = [k for k, _ in raw]
    assert len(keys) == len(set(keys)), "key trùng trong seed"


def test_placeholders_match_between_locales():
    for key, values in load_seed().items():
        sets = [placeholders(values[loc]) for loc in LOCALES]
        assert all(s == sets[0] for s in sets), key


def test_every_used_key_exists_and_every_seed_key_is_used():
    seed = load_seed()
    used, t_keys, dynamic = _used_keys(seed)
    assert not dynamic, "t() phải gọi bằng key cố định (không ghép chuỗi):\n" + "\n".join(dynamic)
    missing = sorted(k for k in used if k not in seed)
    assert not missing, "key dùng trong code nhưng thiếu trong seed:\n" + "\n".join(
        f"{k} ({', '.join(sorted(used[k]))})" for k in missing)
    unknown_t = sorted(k for k in t_keys if k not in seed)
    assert not unknown_t, unknown_t
    unused = sorted(k for k in seed if k not in used)
    assert not unused, "key trong seed không còn được dùng (xóa khỏi seed):\n" + "\n".join(unused)


def test_web_bundle_is_generated_from_seed():
    seed = load_seed()
    assert GENERATED.exists(), "thiếu catalog.gen.json: chạy `cd apps/web && npm run i18n:types`"
    assert json.loads(GENERATED.read_text(encoding="utf-8")) == seed, \
        "catalog.gen.json lệch seed: chạy `cd apps/web && npm run i18n:types`"
    keys_ts = KEYS_TS.read_text(encoding="utf-8")
    for k in seed:
        assert json.dumps(k) in keys_ts, f"keys.gen.ts thiếu {k}: chạy `npm run i18n:types`"
