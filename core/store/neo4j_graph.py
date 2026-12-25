"""Knowledge graph trên Neo4j: nơi duy nhất lưu cạnh pháp lý khi GRAPH_STORE=neo4j (compose, production).

Postgres giữ nội dung (văn bản, chunk, embedding) và quyết định duyệt tay (legal_edge_reviews); Neo4j giữ cấu trúc và
quan hệ. Toàn bộ graph dựng lại được từ corpus JSON nên không cần sao lưu.

Mô hình:
    (:Document)<-[:THUOC_VAN_BAN]-(:Article)<-[:THUOC_DIEU]-(:Provision)<-[:PHIEN_BAN_CUA]-(:Version)
    Cạnh pháp lý (EdgeType) nối các nút chung nhãn :Node {id}. Đích chưa có trong corpus vẫn là nút (:Unresolved,
    :External); khi văn bản đó được nạp sau này, nút được bổ sung nhãn và mọi cạnh cũ tự nối vào.
    Điểm/khoản không có chunk riêng (khoản ngắn được chunk nguyên khoản) là :SubProvision nếu có thật trong văn bản
    (Article.parts); không có thật thì là :Unresolved, để dẫn chiếu hỏng không bị che.
    Chương/Mục không là nút: bãi bỏ cả Mục được trải thành cạnh tới từng Điều (Corpus.build_graph). Term dùng chung giữa
    các văn bản chỉ là mặt chữ; nghĩa nằm ở điều khoản nguồn của cạnh DINH_NGHIA, truy vấn luôn lọc theo văn bản.

Nạp tăng dần: mỗi (:Document) giữ `hash` của phần graph thuộc về nó (nút + cạnh đi ra). sync() chỉ ghi lại văn bản có
hash đổi, mỗi văn bản một transaction, nên thêm văn bản mới không phải nạp lại cả graph và API vẫn đọc được trong lúc nạp.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Any

from core.graph.amendments import AMEND_TYPES, ChainEdge
from core.graph.extract_edges import strip_quotes
from core.graph.review import EdgeKey, edge_key, reviewable
from core.graph.view import EdgeView, dieu_of
from core.models import Edge, EdgeType

if TYPE_CHECKING:
    from core.corpus import Corpus

log = logging.getLogger(__name__)

SCHEMA_VERSION = 2      # tăng khi đổi mô hình nút/cạnh: sync() xóa graph cũ rồi dựng lại
_BATCH = 5000
_LEGAL = "|".join(EdgeType)
# Cạnh được dùng khi trả lời: không bị bác, và nếu chưa chắc chắn thì phải đã được duyệt.
_USABLE = "coalesce(r.verified, NOT r.uncertain)"
_RETURN = ("s.id AS src, t.id AS dst, type(r) AS type, r.evidence AS evidence, r.confidence AS confidence, "
           "r.method AS method, r.uncertain AS uncertain, r.verified AS verified, r.ord AS ord")


def _iso(d) -> str | None:
    return d.isoformat() if d else None


def _edge(r) -> Edge:
    approved = r["uncertain"] and r["verified"]
    return Edge(r["src"], r["dst"], EdgeType(r["type"]), evidence=r["evidence"],
                confidence=1.0 if approved else r["confidence"], method="review" if approved else r["method"])


def _sorted_edges(rows: Iterable) -> list[Edge]:
    """Thứ tự ổn định: theo văn bản nguồn, rồi thứ tự trích cạnh trong văn bản đó (như corpus trong bộ nhớ)."""
    uniq = {(r["src"], r["dst"], r["type"]): r for r in rows}
    return [_edge(r) for r in sorted(uniq.values(), key=lambda r: (r["src"].split(":")[0], r["ord"], r["dst"]))]


RE_PART = re.compile(r"^(?:(?P<khoan>\d{1,3}[a-zđ]?)\s?(?:\.(?!\d)|\))|(?P<diem>[a-zđ]\d*)\))\s", re.MULTILINE)


def parts_in(text: str, pid: str) -> set[str]:
    """Id các khoản/điểm có trong một đoạn văn bản của pid. Bỏ phần trong ngoặc kép: đó là câu chữ của văn bản bị sửa."""
    out: set[str] = set()
    parts = pid.split(":")
    base, khoan = ":".join(parts[:2]), parts[2] if len(parts) > 2 and parts[2].startswith("K") else ""
    for m in RE_PART.finditer(strip_quotes(text)):
        if m.group("khoan"):
            khoan = f"K{m.group('khoan')}"
            out.add(f"{base}:{khoan}")
            continue
        d = m.group("diem")
        out.add(":".join(x for x in (base, khoan, d[0] if len(d) > 1 else "", d) if x))
    return out


def document_payloads(corpus: Corpus) -> dict[str, dict]:
    """doc_id -> phần graph thuộc văn bản đó (nút và cạnh đi ra) kèm hash nội dung."""
    out: dict[str, dict] = {}
    for d in corpus.docs.values():
        out[d.doc_id] = {
            "props": {"title": d.title, "doc_type": str(d.doc_type), "issuer": d.issuer, "status": str(d.status),
                      "issued_date": _iso(d.issued_date), "effective_date": _iso(d.effective_date),
                      "expiry_date": _iso(d.expiry_date), "legal_field": d.legal_field, "source_url": d.source_url},
            "articles": [], "provisions": {}, "versions": [], "edges": []}
    parts: dict[str, set[str]] = defaultdict(set)
    for aid, text in corpus.articles.items():
        parts[aid.split("@")[0]] |= parts_in(text, aid.split("@")[0])
    for c in corpus.chunks.values():
        parts[c.dieu_id] |= parts_in(c.text, c.provision_id)
    for aid, text in corpus.articles.items():
        # "<Điều>@<văn bản sửa>" là toàn văn một phiên bản (đã có ở Version), không phải một Điều khác.
        if "@" not in aid and (p := out.get(aid.split(":")[0])) is not None:
            p["articles"].append({"id": aid, "number": aid.split(":")[1].removeprefix("D"),
                                  "heading": text.split("\n", 1)[0]})
    for c in corpus.chunks.values():
        if (p := out.get(c.doc_id)) is None:
            continue
        if c.provision_id not in p["provisions"] or c.chunk_id == c.provision_id:
            p["provisions"][c.provision_id] = {"id": c.provision_id, "article_id": c.dieu_id, "citation": c.citation}
        p["versions"].append({"id": c.chunk_id, "provision_id": c.provision_id, "kind": c.kind,
                              "source_doc_id": c.source_doc_id or c.doc_id, "valid_from": _iso(c.valid_from),
                              "valid_to": _iso(c.valid_to), "head": c.text[:80]})
    seen: set[EdgeKey] = set()
    skipped = 0
    for uncertain, edges in ((False, corpus.edges), (True, corpus.uncertain_edges)):
        for e in edges:
            if not reviewable(e) or edge_key(e) in seen:   # đích chưa xác định ("?...") hoặc trùng
                continue
            seen.add(edge_key(e))
            if (p := out.get(e.src.split(":")[0])) is None:
                skipped += 1
                continue
            p["edges"].append({"src": e.src, "dst": e.dst, "type": str(e.type), "evidence": e.evidence,
                               "confidence": float(e.confidence), "method": e.method, "uncertain": uncertain,
                               "ord": len(p["edges"])})
    # Chỉ giữ các phần không có chunk riêng: đủ để phân biệt :SubProvision với dẫn chiếu tới chỗ không có thật.
    for p in out.values():
        for a in p["articles"]:
            a["parts"] = sorted(parts[a["id"]] - p["provisions"].keys())
    if skipped:
        log.warning("bỏ %d cạnh có văn bản nguồn không nằm trong corpus", skipped)
    for p in out.values():
        p["provisions"] = list(p["provisions"].values())
        p["hash"] = hashlib.sha256(json.dumps(p, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return out


class Neo4jGraph:
    def __init__(self, uri: str, user: str, password: str, *, database: str = "neo4j", timeout: float = 5.0):
        from neo4j import AsyncGraphDatabase

        self.database = database
        self.driver = AsyncGraphDatabase.driver(
            uri, auth=(user, password), connection_timeout=timeout, connection_acquisition_timeout=timeout * 2,
            max_transaction_retry_time=timeout, notifications_min_severity="OFF")

    @classmethod
    def from_settings(cls, s: Any) -> Neo4jGraph:
        return cls(s.NEO4J_URI, s.NEO4J_USER, s.NEO4J_PASSWORD, database=s.NEO4J_DATABASE)

    @classmethod
    def from_env(cls, settings: Any = None) -> Neo4jGraph:
        """Cho script và job: biến môi trường thắng, rồi tới Settings (.env), rồi mặc định của compose dev."""
        def cfg(name: str, default: str) -> str:
            return os.getenv(name) or getattr(settings, name, "") or default

        return cls(cfg("NEO4J_URI", "bolt://localhost:7687"), cfg("NEO4J_USER", "neo4j"),
                   cfg("NEO4J_PASSWORD", "legalgraph"), database=cfg("NEO4J_DATABASE", "neo4j"))

    async def close(self) -> None:
        await self.driver.close()

    async def ping(self) -> bool:
        try:
            await self._read("RETURN 1 AS ok")
            return True
        except Exception as exc:  # noqa: BLE001
            log.warning("Neo4j không truy cập được: %s", exc)
            return False

    # ------------------------------------------------------------------ chạy Cypher
    async def _read(self, query: str, **params) -> list:
        async def work(tx):
            return [r async for r in await tx.run(query, **params)]

        async with self.driver.session(database=self.database, default_access_mode="READ") as s:
            return await s.execute_read(work)

    async def _write(self, *statements: tuple[str, dict]) -> None:
        """Các câu lệnh trong cùng một transaction."""
        async def work(tx):
            for query, params in statements:
                await (await tx.run(query, **params)).consume()

        async with self.driver.session(database=self.database) as s:
            await s.execute_write(work)

    async def _auto(self, query: str, **params) -> None:
        """Ngoài transaction quản lý: CALL ... IN TRANSACTIONS."""
        async with self.driver.session(database=self.database) as s:
            await (await s.run(query, **params)).consume()

    # ------------------------------------------------------------------ đọc lúc trả lời
    async def expansion(self, provision_ids: Iterable[str]) -> EdgeView:
        """Cạnh quanh các hit để mở rộng một bước: dẫn chiếu đi ra và văn bản hướng dẫn đi vào (của khoản và Điều)."""
        ids = list(dict.fromkeys(x for p in provision_ids for x in (p, dieu_of(p))))
        if not ids:
            return EdgeView([])
        rows = await self._read(
            f"UNWIND $ids AS id MATCH (s:Node {{id: id}})-[r:DAN_CHIEU]->(t) WHERE {_USABLE} RETURN {_RETURN} "
            f"UNION UNWIND $ids AS id MATCH (t:Node {{id: id}})<-[r:HUONG_DAN]-(s) WHERE {_USABLE} RETURN {_RETURN}",
            ids=ids)
        return EdgeView(_sorted_edges(rows))

    async def definitions(self, doc_ids: Iterable[str]) -> EdgeView:
        """Cạnh DINH_NGHIA của các văn bản."""
        rows = await self._read(
            f"UNWIND $ids AS id MATCH (s:Node {{doc_id: id}})-[r:DINH_NGHIA]->(t) WHERE {_USABLE} RETURN {_RETURN}",
            ids=list(dict.fromkeys(doc_ids)))
        return EdgeView(_sorted_edges(rows))

    async def adjustments(self, provision_ids: Iterable[str]) -> EdgeView:
        """Cạnh cần cho amount_adjustments: khoản được các điều này sửa đổi, và văn bản dẫn chiếu tới cả hai nhóm."""
        ids = list(dict.fromkeys(provision_ids))
        rows = await self._read(
            f"UNWIND $ids AS id MATCH (s:Node {{id: id}})-[r:SUA_DOI_BO_SUNG]->(t) WHERE {_USABLE} RETURN {_RETURN}",
            ids=ids)
        targets = list(dict.fromkeys([*ids, *(r["dst"] for r in rows)]))
        rows += await self._read(
            f"UNWIND $ids AS id MATCH (t:Node {{id: id}})<-[r:DAN_CHIEU]-(s) WHERE {_USABLE} RETURN {_RETURN}",
            ids=targets)
        return EdgeView(_sorted_edges(rows))

    async def amendment_chain(self, provision_id: str, *, types: Sequence[EdgeType] = AMEND_TYPES,
                              max_depth: int = 10) -> list[ChainEdge]:
        """Cùng ngữ nghĩa với core.graph.amendments.amendment_chain_memory, mỗi độ sâu một truy vấn."""
        rel = "|".join(EdgeType(t) for t in types)
        best: dict[EdgeKey, ChainEdge] = {}
        frontier = [provision_id]
        for depth in range(1, max_depth + 1):
            # Đích là chính nút, tổ tiên của nút (thay thế cả văn bản) hoặc điều khoản con của nút.
            up = list({":".join(p[:i]) for n in frontier for p in [n.split(":")] for i in range(1, len(p) + 1)})
            rows = await self._read(
                f"UNWIND $up AS id MATCH (t:Node {{id: id}})<-[r:{rel}]-(s) WHERE {_USABLE} RETURN {_RETURN} "
                f"UNION UNWIND $down AS prefix MATCH (t:Node) WHERE t.id STARTS WITH prefix "
                f"MATCH (t)<-[r:{rel}]-(s) WHERE {_USABLE} RETURN {_RETURN}",
                up=up, down=[n + ":" for n in dict.fromkeys(frontier)])
            frontier = []
            for e in _sorted_edges(rows):
                if edge_key(e) not in best:
                    best[edge_key(e)] = ChainEdge(e, depth)
                    frontier.append(e.src)
            if not frontier:
                break
        return sorted(best.values(), key=lambda c: (c.depth, c.edge.src, c.edge.dst))

    # ------------------------------------------------------------------ duyệt cạnh
    async def pending_edges(self) -> list[Edge]:
        return _sorted_edges(await self._read(
            f"MATCH (s:Node)-[r:{_LEGAL}]->(t) WHERE r.uncertain AND r.verified IS NULL RETURN {_RETURN}"))

    async def has_edge(self, key: EdgeKey) -> bool:
        src, dst, type_ = key
        if type_ not in EdgeType.__members__:
            return False
        return bool(await self._read(
            f"MATCH (:Node {{id: $src}})-[r:{type_}]->(:Node {{id: $dst}}) RETURN 1 AS ok LIMIT 1", src=src, dst=dst))

    async def apply_reviews(self, decisions: dict[EdgeKey, bool]) -> None:
        """Ghi quyết định duyệt lên cạnh. Quyết định cho cạnh không còn trong graph bị bỏ qua."""
        groups: dict[str, list[dict]] = defaultdict(list)
        for (src, dst, type_), verified in decisions.items():
            if type_ in EdgeType.__members__:
                groups[type_].append({"src": src, "dst": dst, "verified": verified})
        if groups:
            await self._write(*[(
                (f"UNWIND $rows AS x MATCH (:Node {{id: x.src}})-[r:{t}]->(:Node {{id: x.dst}}) "
                "SET r.verified = x.verified"), {"rows": rows}) for t, rows in groups.items()])

    # ------------------------------------------------------------------ toàn graph
    async def document_ids(self) -> set[str]:
        return {r["id"] for r in await self._read("MATCH (d:Document) WHERE d.hash IS NOT NULL RETURN d.id AS id")}

    async def all_edges(self) -> tuple[list[Edge], list[Edge]]:
        """(cạnh dùng được, cạnh chờ duyệt): cho diff trước khi nạp và kiểm tra."""
        rows = await self._read(f"MATCH (s:Node)-[r:{_LEGAL}]->(t) RETURN {_RETURN}")
        return (_sorted_edges(r for r in rows if (r["verified"] if r["verified"] is not None else not r["uncertain"])),
                _sorted_edges(r for r in rows if r["uncertain"] and r["verified"] is None))

    async def counts(self) -> dict[str, int]:
        r = (await self._read(
            f"CALL () {{ MATCH (d:Document) RETURN count(d) AS documents }} "
            f"CALL () {{ MATCH (:Node)-[r:{_LEGAL}]->() RETURN count(r) AS edges, "
            "count(CASE WHEN r.uncertain THEN 1 END) AS uncertain_edges } "
            "RETURN documents, edges, uncertain_edges"))[0]
        return dict(r)

    # ------------------------------------------------------------------ nạp
    async def _ensure_schema(self) -> None:
        rows = await self._read("OPTIONAL MATCH (m:GraphMeta) WITH max(m.schema) AS schema "
                                "RETURN schema, EXISTS { MATCH (n) WHERE NOT n:GraphMeta } AS has_data")
        if rows[0]["schema"] != SCHEMA_VERSION and rows[0]["has_data"]:
            log.info("graph Neo4j có mô hình cũ (%s): xóa và dựng lại từ corpus", rows[0]["schema"])
            await self._auto("MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 10000 ROWS")
        for ddl in ("CREATE CONSTRAINT node_id IF NOT EXISTS FOR (n:Node) REQUIRE n.id IS UNIQUE",
                    "CREATE CONSTRAINT version_id IF NOT EXISTS FOR (v:Version) REQUIRE v.id IS UNIQUE",
                    "CREATE CONSTRAINT meta_id IF NOT EXISTS FOR (m:GraphMeta) REQUIRE m.id IS UNIQUE",
                    "CREATE INDEX node_doc IF NOT EXISTS FOR (n:Node) ON (n.doc_id)",
                    "CREATE INDEX version_doc IF NOT EXISTS FOR (v:Version) ON (v.doc_id)"):
            await self._write((ddl, {}))    # transaction quản lý: tự thử lại khi deadlock với replica khác
        await self._write(("CALL db.awaitIndexes(60)", {}))
        await self._write(("MERGE (m:GraphMeta {id: 1}) SET m.schema = $v", {"v": SCHEMA_VERSION}))

    @staticmethod
    def _clear_document(doc_id: str, *, root: bool) -> list[tuple[str, dict]]:
        """Gỡ phần graph cũ của văn bản (root: gỡ cả nút văn bản). Nút còn được văn bản khác trỏ tới thì chỉ giữ id:
        nhãn, trích dẫn, tên... cũ không được sót lại trên nút không còn nội dung."""
        return [
            ("MATCH (v:Version {doc_id: $doc}) DETACH DELETE v", {"doc": doc_id}),
            ("MATCH (:Node {doc_id: $doc})-[r]->() DELETE r", {"doc": doc_id}),
            (("MATCH (n:Node {doc_id: $doc}) WHERE $root OR n.id <> $doc "
             "REMOVE n:Document:Article:Provision:SubProvision SET n = {id: n.id} "
             "WITH n WHERE NOT EXISTS { (n)--() } DELETE n"), {"doc": doc_id, "root": root}),
        ]

    async def _write_document(self, doc_id: str, p: dict, reviews: dict[EdgeKey, bool]) -> None:
        stmts: list[tuple[str, dict]] = [
            # Ghi nút văn bản trước: giữ khóa để hai tiến trình không cùng nạp một văn bản.
            (("MERGE (d:Node {id: $doc}) SET d:Document, d.doc_id = $doc, d.hash = $hash, d += $props, "
             "d.issued_date = date($props.issued_date), d.effective_date = date($props.effective_date), "
             "d.expiry_date = date($props.expiry_date) REMOVE d:Unresolved:External"),
             {"doc": doc_id, "hash": p["hash"], "props": p["props"]}),
            *self._clear_document(doc_id, root=False),
        ]

        def add(query: str, rows: list[dict]) -> None:
            stmts.extend((query, {"doc": doc_id, "rows": rows[i:i + _BATCH]}) for i in range(0, len(rows), _BATCH))

        add("MATCH (d:Node {id: $doc}) UNWIND $rows AS x MERGE (a:Node {id: x.id}) "
            "SET a:Article, a.doc_id = $doc, a.number = x.number, a.heading = x.heading, a.parts = x.parts "
            "REMOVE a:Unresolved:SubProvision MERGE (a)-[:THUOC_VAN_BAN]->(d)", p["articles"])
        add("UNWIND $rows AS x MERGE (p:Node {id: x.id}) SET p:Provision, p.doc_id = $doc, p.citation = x.citation "
            "REMOVE p:Unresolved:SubProvision "
            "WITH p, x MATCH (a:Node {id: x.article_id}) WHERE a <> p MERGE (p)-[:THUOC_DIEU]->(a)", p["provisions"])
        add("UNWIND $rows AS x MATCH (p:Node {id: x.provision_id}) "
            "CREATE (:Version {id: x.id, doc_id: $doc, provision_id: x.provision_id, source_doc_id: x.source_doc_id, "
            "kind: x.kind, head: x.head, valid_from: date(x.valid_from), valid_to: date(x.valid_to)})-[:PHIEN_BAN_CUA]->(p)",
            p["versions"])
        by_type: dict[str, list[dict]] = defaultdict(list)
        for e in p["edges"]:
            by_type[e["type"]].append(e | {"verified": reviews.get((e["src"], e["dst"], e["type"]))})
        for type_, rows in by_type.items():
            add("UNWIND $rows AS x MERGE (s:Node {id: x.src}) SET s.doc_id = $doc MERGE (t:Node {id: x.dst}) "
                f"CREATE (s)-[:{EdgeType(type_)} {{evidence: x.evidence, confidence: x.confidence, method: x.method, "
                "uncertain: x.uncertain, verified: x.verified, ord: x.ord}]->(t)", rows)
        await self._write(*stmts)

    async def _relabel(self) -> None:
        """Nhãn cho nút chỉ xuất hiện ở đầu cạnh: thuật ngữ, điểm/khoản nằm trong chunk của cha, văn bản chưa nạp."""
        loose = "n:Node AND NOT n:Document AND NOT n:Article AND NOT n:Provision"
        await self._write(
            (f"MATCH (n:Node) WHERE {loose} AND NOT EXISTS {{ (n)-[:{_LEGAL}]-() }} DETACH DELETE n", {}),
            ((f"MATCH (n:Node) WHERE {loose} REMOVE n:Unresolved:External:SubProvision "
             "WITH n OPTIONAL MATCH (n)-[old:THUOC_DIEU]->() DELETE old"), {}),
            (f"MATCH (n:Node) WHERE {loose} AND n.id STARTS WITH 'term:' SET n:Term, n.name = substring(n.id, 5)", {}),
            (f"MATCH (n:Node) WHERE {loose} AND n.id STARTS WITH 'ext/' SET n:External", {}),
            ((f"MATCH (n:Node) WHERE {loose} AND NOT n:Term AND NOT n:External AND n.id CONTAINS ':D' "
             "WITH n, split(n.id, ':') AS parts MATCH (a:Article {id: parts[0] + ':' + parts[1]}) "
             # khoản dài được tách theo điểm: khoản không có chunk của chính nó nhưng các điểm của nó thì có
             "WHERE n.id IN a.parts OR EXISTS { MATCH (k:Provision {doc_id: a.doc_id}) WHERE k.id STARTS WITH n.id + ':' } "
             "WITH n, [i IN range(size(parts) - 1, 2, -1) | reduce(s = parts[0], x IN parts[1..i] | s + ':' + x)] AS up "
             "CALL (n, up) { UNWIND up AS aid MATCH (p:Node {id: aid}) WHERE p:Provision OR p:Article "
             "RETURN p LIMIT 1 } SET n:SubProvision MERGE (n)-[:THUOC_DIEU]->(p)"), {}),
            ((f"MATCH (n:Node) WHERE {loose} AND NOT n:Term AND NOT n:External AND NOT n:SubProvision "
             "SET n:Unresolved"), {}))

    async def sync(self, corpus: Corpus, *, reviews: dict[EdgeKey, bool] | None = None, prune: bool = True) -> dict:
        """Đưa graph về đúng với corpus; chỉ ghi văn bản có thay đổi. prune: gỡ văn bản không còn trong corpus."""
        if not corpus.docs:
            raise ValueError("corpus rỗng: không đồng bộ graph")
        reviews = reviews or {}
        await self._ensure_schema()
        payloads = document_payloads(corpus)
        have = {r["id"]: r["hash"] for r in await self._read(
            "MATCH (d:Document) RETURN d.id AS id, d.hash AS hash")}
        changed = [i for i, p in payloads.items() if have.get(i) != p["hash"]]
        removed = [i for i in have if i not in payloads] if prune else []
        # Nhãn chỉ được dọn ở cuối; đánh dấu dở dang để lần sau làm tiếp nếu tiến trình chết giữa chừng.
        dirty = (await self._read("MATCH (m:GraphMeta {id: 1}) RETURN coalesce(m.dirty, false) AS d"))[0]["d"]
        if changed or removed or dirty:
            await self._write(("MATCH (m:GraphMeta {id: 1}) SET m.dirty = true", {}))
            for i in changed:
                await self._write_document(i, payloads[i], reviews)
            for i in removed:
                await self._write(*self._clear_document(i, root=True))
            await self._relabel()
            await self._write(("MATCH (m:GraphMeta {id: 1}) SET m.dirty = false, m.synced_at = datetime()", {}))
        await self.apply_reviews(reviews)
        return {"changed_documents": len(changed), "removed_documents": len(removed), **await self.counts()}


async def load_graph(corpus: Corpus, settings_or_dsn: Any) -> dict:
    """Đồng bộ graph kèm quyết định duyệt tay trong Postgres (settings hoặc DSN). Cho CLI và job cập nhật corpus."""
    from core.graph.review import load_edge_reviews
    from core.store.postgres import create_pool

    pool = await create_pool(settings_or_dsn, max_size=1)
    graph = Neo4jGraph.from_env(None if isinstance(settings_or_dsn, str) else settings_or_dsn)
    try:
        async with pool.acquire() as con:
            reviews = await load_edge_reviews(con)
        return await graph.sync(corpus, reviews=reviews)
    finally:
        await graph.close()
        await pool.close()


__all__ = ["Neo4jGraph", "document_payloads", "load_graph"]
