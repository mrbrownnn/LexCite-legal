"""Bản dịch giao diện (vi/en) lưu trong DB, không dùng thư viện i18n.

- Nguồn gốc: db/seed/ui_messages.json `{key: {"vi": "...", "en": "..."}}`. `migrate` nạp vào bảng ui_messages
  (upsert, không ghi đè dòng quản trị viên đã sửa: source = 'admin').
- `catalog` là bản sao trong bộ nhớ của mỗi tiến trình (khởi tạo từ seed, rồi nạp DB lúc khởi động). Khi quản trị
  viên sửa, `i18n:version` trong Redis tăng lên; tiến trình khác thấy version đổi thì nạp lại (tối đa 10 giây).
- `tr(key, locale, **params)`: thay `{tên}` bằng tham số. Thiếu bản dịch -> tiếng Việt -> chính key (và ghi log).
- Kiểm tra chặt: hai ngôn ngữ cùng tập key, cùng tập `{placeholder}`, không có giá trị rỗng (validate_seed).
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("i18n")

LOCALES: tuple[str, ...] = ("vi", "en")
DEFAULT_LOCALE = "vi"
SEED_PATH = Path(__file__).resolve().parents[2] / "db" / "seed" / "ui_messages.json"
KEY_RE = re.compile(r"^[a-z][a-zA-Z0-9_]*(\.[a-zA-Z0-9_]+)+$")
PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")
VERSION_KEY = "i18n:version"
BUNDLE_KEY = "i18n:bundle:{locale}"
CHECK_INTERVAL_S = 10.0


TAG_RE = re.compile(r"</?([a-z][a-z0-9]*)>")


def placeholders(text: str) -> set[str]:
    """Tham số `{tên}` và thẻ định dạng `<b>`, `<link>` (web dựng thành phần tử): phải giống nhau giữa các ngôn ngữ."""
    text = text or ""
    return set(PLACEHOLDER_RE.findall(text)) | {f"<{t}>" for t in TAG_RE.findall(text)}


def interpolate(text: str, params: dict) -> str:
    """Thay `{tên}`; placeholder không có tham số thì giữ nguyên (không ném lỗi giữa chừng một email)."""
    if not params:
        return text
    return PLACEHOLDER_RE.sub(lambda m: str(params[m.group(1)]) if m.group(1) in params else m.group(0), text)


@lru_cache
def load_seed(path: Path = SEED_PATH) -> dict[str, dict[str, str]]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def validate_seed(seed: dict[str, dict[str, str]]) -> list[str]:
    """Danh sách vấn đề của file seed (rỗng = hợp lệ)."""
    problems = []
    for key, values in seed.items():
        if not KEY_RE.match(key):
            problems.append(f"{key}: tên key không hợp lệ")
        if not isinstance(values, dict) or set(values) != set(LOCALES):
            problems.append(f"{key}: cần đúng các ngôn ngữ {LOCALES}, có {sorted(values) if isinstance(values, dict) else values}")
            continue
        for loc in LOCALES:
            if not isinstance(values[loc], str) or not values[loc].strip():
                problems.append(f"{key}.{loc}: giá trị rỗng")
        sets = {loc: placeholders(values[loc]) for loc in LOCALES}
        if len({frozenset(s) for s in sets.values()}) > 1:
            problems.append(f"{key}: placeholder khác nhau giữa các ngôn ngữ {sets}")
    return problems


def seed_by_locale(seed: dict[str, dict[str, str]] | None = None) -> dict[str, dict[str, str]]:
    seed = seed if seed is not None else load_seed()
    return {loc: {k: v[loc] for k, v in seed.items() if v.get(loc)} for loc in LOCALES}


def normalize_locale(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip().lower().replace("_", "-").split("-")[0]
    return v if v in LOCALES else None


def parse_accept_language(header: str | None) -> str | None:
    """Ngôn ngữ hỗ trợ có q cao nhất trong Accept-Language (None nếu không có)."""
    best, best_q = None, 0.0
    for i, part in enumerate((header or "").split(",")):
        lang, _, params = part.strip().partition(";")
        loc = normalize_locale(lang)
        q = 1.0
        m = re.search(r"q=([0-9.]+)", params)
        if m:
            try:
                q = float(m.group(1))
            except ValueError:
                q = 0.0
        q -= i * 1e-6  # cùng q: ưu tiên mục đứng trước
        if loc and q > best_q:
            best, best_q = loc, q
    return best


def bundle_version(messages: dict[str, str]) -> str:
    raw = json.dumps(messages, ensure_ascii=False, sort_keys=True).encode()
    return hashlib.sha256(raw).hexdigest()[:16]


class Catalog:
    def __init__(self) -> None:
        self.messages = seed_by_locale()
        self.version: str | None = None  # giá trị i18n:version trong Redis lúc nạp
        self._checked = 0.0
        self._reported: set[tuple[str, str]] = set()

    def has(self, key: str) -> bool:
        return key in self.messages[DEFAULT_LOCALE]

    def tr(self, key: str, locale: str | None = None, **params) -> str:
        loc = locale if locale in LOCALES else DEFAULT_LOCALE
        text = self.messages[loc].get(key)
        if text is None:
            if (loc, key) not in self._reported:
                self._reported.add((loc, key))
                log.error("thiếu bản dịch %s cho %s", key, loc)
            text = self.messages[DEFAULT_LOCALE].get(key, key)
        return interpolate(text, params)

    async def load(self, db) -> None:
        """Nạp toàn bộ ui_messages từ DB đè lên seed (key thiếu trong DB vẫn dùng seed)."""
        async with db.tx() as conn:
            rows = await conn.fetch("SELECT locale, key, value FROM ui_messages")
        merged = seed_by_locale()
        for r in rows:
            if r["locale"] in merged:
                merged[r["locale"]][r["key"]] = r["value"]
        self.messages = merged

    async def refresh_if_stale(self, st) -> None:
        """Gọi trên mỗi request; chỉ hỏi Redis tối đa mỗi CHECK_INTERVAL_S giây."""
        now = time.monotonic()
        if now - self._checked < CHECK_INTERVAL_S:
            return
        self._checked = now
        try:
            v = await st.redis.get(VERSION_KEY)
            if v != self.version:
                await self.load(st.db)
                self.version = v
        except Exception as exc:  # noqa: BLE001 - lỗi Redis/DB không được làm hỏng request
            log.warning("không làm mới được bản dịch: %s", exc)


catalog = Catalog()


def tr(key: str, locale: str | None = None, **params) -> str:
    return catalog.tr(key, locale, **params)


def request_locale(request) -> str:
    """Accept-Language (nếu có ngôn ngữ hỗ trợ) -> ngôn ngữ của người dùng trong token -> mặc định."""
    loc = parse_accept_language(request.headers.get("accept-language"))
    if loc:
        return loc
    auth = getattr(request.state, "auth", None)
    return normalize_locale(getattr(auth, "locale", None)) or DEFAULT_LOCALE


async def user_locale(conn, user_id) -> str:
    if not user_id:
        return DEFAULT_LOCALE
    v = await conn.fetchval("SELECT locale FROM users WHERE id = $1", user_id)
    return normalize_locale(v) or DEFAULT_LOCALE


# ---------------------------------------------------------------------- seed -> DB
async def sync_seed(conn, seed: dict[str, dict[str, str]] | None = None) -> dict[str, int]:
    """Upsert seed vào ui_messages. Dòng source='admin' giữ nguyên value (chỉ cập nhật seed_value).
    Key không còn trong seed bị xóa (không còn dùng ở đâu)."""
    seed = seed if seed is not None else load_seed()
    problems = validate_seed(seed)
    if problems:
        raise ValueError("seed ui_messages không hợp lệ:\n" + "\n".join(problems[:20]))
    rows = [(loc, k, v[loc]) for k, v in seed.items() for loc in LOCALES]
    status = await conn.execute(
        "INSERT INTO ui_messages (locale, key, value, seed_value, source) "
        "SELECT l, k, v, v, 'seed' FROM unnest($1::text[], $2::text[], $3::text[]) AS t(l, k, v) "
        "ON CONFLICT (locale, key) DO UPDATE SET "
        "  value = CASE WHEN ui_messages.source = 'seed' THEN EXCLUDED.value ELSE ui_messages.value END, "
        "  seed_value = EXCLUDED.seed_value, "
        "  updated_at = CASE WHEN ui_messages.source = 'seed' AND ui_messages.value <> EXCLUDED.value "
        "                    THEN now() ELSE ui_messages.updated_at END "
        "WHERE ui_messages.seed_value IS DISTINCT FROM EXCLUDED.seed_value "
        "   OR (ui_messages.source = 'seed' AND ui_messages.value <> EXCLUDED.value)",
        [r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows])
    removed = await conn.execute("DELETE FROM ui_messages WHERE NOT (key = ANY($1::text[]))", list(seed))
    return {"upserted": int(status.split()[-1]), "removed": int(removed.split()[-1])}


async def missing_in_db(db, seed: dict[str, dict[str, str]] | None = None) -> dict[str, list[str]]:
    """Key có trong seed nhưng thiếu (hoặc rỗng) trong DB, theo ngôn ngữ."""
    seed = seed if seed is not None else load_seed()
    async with db.tx() as conn:
        rows = await conn.fetch("SELECT locale, key FROM ui_messages WHERE value <> ''")
    have = {(r["locale"], r["key"]) for r in rows}
    return {loc: sorted(k for k in seed if (loc, k) not in have) for loc in LOCALES}


# ---------------------------------------------------------------------- bundle cho web
async def get_bundle(st, locale: str) -> dict:
    key = BUNDLE_KEY.format(locale=locale)
    cached = await st.redis.get(key)
    if cached:
        return json.loads(cached)
    async with st.db.tx() as conn:
        rows = await conn.fetch("SELECT key, value FROM ui_messages WHERE locale = $1", locale)
    messages = seed_by_locale()[locale] | {r["key"]: r["value"] for r in rows}
    bundle = {"locale": locale, "version": bundle_version(messages), "messages": dict(sorted(messages.items()))}
    await st.redis.set(key, json.dumps(bundle, ensure_ascii=False), ex=3600)
    return bundle


async def invalidate(st) -> None:
    """Sau khi sửa bản dịch: xóa cache bundle, tăng version (tiến trình khác nạp lại), nạp lại tiến trình này."""
    await st.redis.delete(*[BUNDLE_KEY.format(locale=loc) for loc in LOCALES])
    catalog.version = str(await st.redis.incr(VERSION_KEY))
    await catalog.load(st.db)
