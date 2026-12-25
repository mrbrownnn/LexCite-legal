"""Corpus trong bộ nhớ: văn bản, chunk, toàn văn Điều, cạnh graph.

Dùng cho dev, test và bộ đánh giá. Bản production nạp cùng dữ liệu này vào
Postgres (xem core/store/postgres.py); logic hiệu lực và mở rộng graph dùng chung.
"""
from __future__ import annotations

import bisect
import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

from core.graph.effective_dates import NOTE
from core.ingest.chunk import build_chunks
from core.ingest.parse_structure import parse_text
from core.models import Chunk, DocType, Document, Edge, EdgeType, ValidityStatus
from core.text.normalize import fold_for_match

_RE_NAME_YEAR = re.compile(r"\s*năm\s+(\d{4})\b")
_RE_SHORT_REF = re.compile(
    r"^(bộ luật|luật|nghị định|thông tư liên tịch|thông tư|nghị quyết|quyết định|pháp lệnh)\s+(?:số\s+)?"
    r"(\d{1,4})(?:/(\d{4}))?(?![\d/])"
)


def _natural_key(pid: str) -> list:
    """Thứ tự tự nhiên: D2 < D10, K3 < K3a < K4; câu dẫn (intro) đứng đầu, đoạn kết (tail) đứng cuối."""
    pid = pid.split("@")[0].replace(":intro", ":!").replace(":tail", ":~")
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", pid)]


@dataclass
class Corpus:
    docs: dict[str, Document] = field(default_factory=dict)
    chunks: dict[str, Chunk] = field(default_factory=dict)
    articles: dict[str, str] = field(default_factory=dict)       # dieu_id -> toàn văn Điều
    edges: list[Edge] = field(default_factory=list)
    uncertain_edges: list[Edge] = field(default_factory=list)
    _out: dict[str, list[Edge]] = field(default_factory=lambda: defaultdict(list), repr=False)
    _in: dict[str, list[Edge]] = field(default_factory=lambda: defaultdict(list), repr=False)
    _by_provision: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list), repr=False)
    _by_dieu: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list), repr=False)
    # provision_id đã sắp xếp: chunks_for_provision tìm theo tiền tố bằng bisect (O(log n + số kết quả)).
    _pid_sorted: list[str] | None = field(default=None, repr=False)
    _parsed: dict = field(default_factory=dict, repr=False)

    # ---------- nạp dữ liệu ----------
    def add_document(self, doc: Document, text: str) -> None:
        parsed = parse_text(text, doc.doc_id)
        chunks, articles = build_chunks(parsed, doc)
        self.docs[doc.doc_id] = doc
        self._parsed[doc.doc_id] = parsed
        self.articles.update(articles)
        for c in chunks:
            self._put_chunk(c)

    def _put_chunk(self, c: Chunk) -> None:
        self.chunks[c.chunk_id] = c
        if c.provision_id not in self._by_provision and self._pid_sorted is not None:
            bisect.insort(self._pid_sorted, c.provision_id)
        if c.chunk_id not in self._by_provision[c.provision_id]:
            self._by_provision[c.provision_id].append(c.chunk_id)
        if c.chunk_id not in self._by_dieu[c.dieu_id]:
            self._by_dieu[c.dieu_id].append(c.chunk_id)

    def build_graph(self) -> None:
        """Trích cạnh cho mọi văn bản rồi áp dụng hiệu lực. Gọi sau khi đã add hết văn bản."""
        from core.graph.extract_edges import extract_edges
        from core.graph.validity import apply_validity, expand_sections

        self.edges, self.uncertain_edges = [], []
        from core.graph.manifest_edges import confirmed_by_manifest, manifest_edges, reconcile

        article_ids = {n.node_id for p in self._parsed.values() for n in p.articles()}

        def has_article(aid: str) -> bool:
            return aid in article_ids

        for doc_id, parsed in self._parsed.items():
            r = extract_edges(parsed, self.docs[doc_id], self.resolve_doc, has_article)
            self.edges += expand_sections(r.edges, self._parsed)
            self.uncertain_edges += r.uncertain
        # Metadata chính thức (manifest) thắng regex: cạnh thay thế cả văn bản trái với nó -> uncertain;
        # quan hệ khai báo trong manifest (replaced_by / replaces / guides) mà regex chưa tìm thấy -> cạnh mới.
        self.edges, self.uncertain_edges = reconcile(self.docs, self.edges, self.uncertain_edges)
        self.edges += manifest_edges(self.docs, self.edges)
        self.uncertain_edges = confirmed_by_manifest(self.uncertain_edges, self.edges)
        self._index_edges()
        apply_validity(self)

    def add_edges(self, edges: list[Edge]) -> None:
        self.edges += edges
        self._index_edges()

    def _index_edges(self) -> None:
        self._out, self._in = defaultdict(list), defaultdict(list)
        for e in dict.fromkeys(self.edges):
            self._out[e.src].append(e)
            self._in[e.dst].append(e)

    # ---------- tra cứu ----------
    def resolve_doc(self, name: str, so_hieu: str | None, *, prefer: tuple[str, ...] | list[str] = (),
                    before: date | None = None) -> str | None:
        """Số hiệu -> doc_id; hoặc tên văn bản -> doc_id khớp alias dài nhất.

        Nhiều văn bản cùng tên ("Luật Thuế thu nhập cá nhân" 2007 và 2025): ưu tiên văn bản trong `prefer`
        (ví dụ trường `amends` chính thức của văn bản đang trích), rồi văn bản mới nhất ban hành không sau
        `before` (ngày ban hành của văn bản đang trích dẫn), rồi văn bản mới nhất.
        """
        if so_hieu:
            return so_hieu if so_hieu in self.docs else None
        key = fold_for_match(name)
        if not key:
            return None
        hits: dict[str, int] = {}
        for d in self.docs.values():
            for alias in [d.title, d.display_name, *d.aliases]:
                a = fold_for_match(alias)
                if key == a or (key.startswith(a) and len(a) >= 8):
                    hits[d.doc_id] = max(hits.get(d.doc_id, 0), len(a))
        if hits:
            # "Luật Đầu tư năm 2020" không phải Luật Đầu tư 143/2025/QH15: năm ghi sau tên phải là năm ban hành.
            hits = {i: n for i, n in hits.items() if not (ym := _RE_NAME_YEAR.match(key[n:]))
                    or (d := self.docs[i].issued_date) is None or d.year == int(ym.group(1))}
            if not hits:
                return None
        if hits:
            top = max(hits.values())
            ties = [i for i, n in hits.items() if n == top]
            if len(ties) > 1:
                if pref := [i for i in ties if i in prefer]:
                    ties = pref
                elif before:
                    ties = [i for i in ties if (self.docs[i].issued_date or date.min) <= before]
                    if not ties:
                        # Mọi văn bản cùng tên đều ban hành sau văn bản đang trích: đích là một văn bản cũ hơn không
                        # có trong corpus ("Luật Nhà ở" trong Luật 03/2022/QH15 là Luật Nhà ở 2014, không phải 2023/2026).
                        return None
            elif before and ties[0] not in prefer and (
                    (self.docs[ties[0]].issued_date or date.min) > before + timedelta(days=365)):
                # Văn bản duy nhất khớp tên ban hành hơn một năm sau văn bản đang trích: đích là văn bản cùng tên đời
                # trước không có trong corpus ("Luật Đầu tư công" trong Luật 03/2022/QH15 là Luật 39/2019/QH14, không
                # phải 58/2024/QH15). Cho phép lệch dưới một năm: các luật cùng kỳ họp dẫn chiếu lẫn nhau.
                return None
            return max(ties, key=lambda i: (self.docs[i].issued_date or date.min, i))
        return self._resolve_short_number(key)

    def _resolve_short_number(self, key: str) -> str | None:
        """"Nghị định 145" / "nghị định số 145/2020": số hiệu rút gọn, chỉ nhận khi khớp duy nhất."""
        m = _RE_SHORT_REF.match(key)
        if not m:
            return None
        kind, num, year = m.group(1), m.group(2), m.group(3)
        prefix = f"{int(num)}/" + (f"{year}/" if year else "")
        hits = [d.doc_id for d in self.docs.values()
                if d.doc_id.lstrip("0").startswith(prefix) and fold_for_match(d.doc_type.value) in kind]
        return hits[0] if len(hits) == 1 else None

    def chunks_for_provision(self, pid: str, as_of: date | None = None) -> list[Chunk]:
        """Chunk của một điều khoản và mọi điều khoản con (Điều -> các Khoản)."""
        if self._pid_sorted is None:
            self._pid_sorted = sorted(self._by_provision)
        pids = self._pid_sorted
        matched = [pid] if pid in self._by_provision else []
        # Mọi id bắt đầu bằng "pid:" nằm liền nhau trong danh sách đã sắp xếp.
        prefix = pid + ":"
        i = bisect.bisect_left(pids, prefix)
        while i < len(pids) and pids[i].startswith(prefix):
            matched.append(pids[i])
            i += 1
        out = []
        for p in matched:
            for cid in self._by_provision[p]:
                c = self.chunks[cid]
                if as_of is None or c.is_valid_at(as_of):
                    out.append(c)
        return out

    def out_edges(self, node_id: str, types: set[EdgeType] | None = None) -> list[Edge]:
        return [e for e in self._out.get(node_id, []) if not types or e.type in types]

    def in_edges(self, node_id: str, types: set[EdgeType] | None = None) -> list[Edge]:
        return [e for e in self._in.get(node_id, []) if not types or e.type in types]

    def article_text(self, chunk: Chunk, as_of: date | None = None) -> str:
        """Toàn văn Điều tại ngày áp dụng.

        Điều chưa từng bị sửa: trả về bản gốc. Điều có khoản bị sửa/bãi bỏ: ghép lại từ
        các chunk còn hiệu lực tại as_of, để model không bao giờ thấy nội dung đã hết hiệu lực.
        """
        ids = self._by_dieu.get(chunk.dieu_id, [])
        members = [self.chunks[i] for i in ids]
        # Khoản có ngày hiệu lực riêng hoặc kèm lưu ý hiệu lực cũng phải ghép lại, dù Điều chưa từng bị sửa.
        changed = (any(m.amended_by or m.source_doc_id != m.doc_id or NOTE in m.text for m in members)
                   or len({(m.valid_from, m.valid_to) for m in members}) > 1)
        if not changed or as_of is None:
            return self.articles.get(chunk.dieu_id) or chunk.text
        valid = sorted((m for m in members if m.is_valid_at(as_of)), key=lambda m: _natural_key(m.provision_id))
        header = (self.articles.get(chunk.dieu_id) or "").split("\n", 1)[0]
        # Điều được thay cả nội dung: lấy tiêu đề của phiên bản mới nhất đang hiệu lực.
        for m in sorted(valid, key=lambda m: m.valid_from or date.min, reverse=True):
            if m.source_doc_id != m.doc_id and (v := self.articles.get(f"{chunk.dieu_id}@{m.source_doc_id}")):
                header = v.split("\n", 1)[0]
                break
        lines = [header] if header else []
        # Lưu ý chung cho cả Điều (Chương có thời hạn): chỉ ghi một lần ở cuối.
        shared = [ln for ln in (valid[0].text.splitlines() if len(valid) > 1 else [])
                  if ln.startswith(NOTE) and all(ln in m.text for m in valid)]
        for m in valid:
            note = f" (được sửa đổi, bổ sung bởi văn bản số {m.source_doc_id})" if m.source_doc_id != m.doc_id else ""
            lines.append("\n".join(ln for ln in m.text.splitlines() if ln not in shared) + note if shared else m.text + note)
        return "\n".join([*lines, *shared]) or chunk.text

    def valid_chunks(self, as_of: date) -> list[Chunk]:
        return [c for c in self.chunks.values() if c.is_valid_at(as_of)]

    # ---------- lưu / đọc ----------
    def save(self, path: Path) -> None:
        def enc(o):
            if isinstance(o, date):
                return o.isoformat()
            raise TypeError(o)

        data = {
            "docs": [asdict(d) for d in self.docs.values()],
            "chunks": [asdict(c) for c in self.chunks.values()],
            "articles": self.articles,
            "edges": [asdict(e) for e in self.edges],
            "uncertain_edges": [asdict(e) for e in self.uncertain_edges],
        }
        path.write_text(json.dumps(data, ensure_ascii=False, default=enc, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> Corpus:
        data = json.loads(path.read_text(encoding="utf-8"))
        c = cls()

        def d(v):
            return date.fromisoformat(v) if v else None

        for x in data["docs"]:
            x.update(doc_type=DocType(x["doc_type"]), status=ValidityStatus(x["status"]),
                     issued_date=d(x["issued_date"]), effective_date=d(x["effective_date"]),
                     expiry_date=d(x["expiry_date"]))
            c.docs[x["doc_id"]] = Document(**x)
        for x in data["chunks"]:
            x.update(valid_from=d(x["valid_from"]), valid_to=d(x["valid_to"]))
            c._put_chunk(Chunk(**x))
        c.articles = data["articles"]
        c.edges = [Edge(**{**e, "type": EdgeType(e["type"])}) for e in data["edges"]]
        c.uncertain_edges = [Edge(**{**e, "type": EdgeType(e["type"])}) for e in data.get("uncertain_edges", [])]
        c._index_edges()
        return c
