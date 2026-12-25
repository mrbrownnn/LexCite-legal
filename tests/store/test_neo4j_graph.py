"""Test core/store/neo4j_graph.py trên Neo4j thật (cách chạy, cảnh báo xóa graph: tests/graph_env.py)."""
from __future__ import annotations

import asyncio
import copy
import json
from datetime import date
from pathlib import Path

import pytest

from core.corpus import Corpus
from core.graph.amendments import AMEND_TYPES, amendment_chain_memory
from core.graph.expand import expand_definitions, expand_one_hop
from core.graph.review import apply_edge_reviews, edge_key
from core.graph.validity import amount_adjustments
from core.ingest.cli import build_corpus
from core.models import Edge, EdgeType, ScoredChunk
from tests import graph_env
from tests.graph_env import snapshot, wipe

ROOT = Path(__file__).resolve().parents[2]
BLLD, BASE, AMEND, DECREE = "45/2019/QH14", "01/2090/QH99", "02/2094/QH99", "03/2091/NĐ-CP"
LATER, ADJUST = "04/2096/QH99", "05/2095/UBTVQH99"

LATER_TEXT = """VĂN BẢN GIẢ LẬP CHỈ DÙNG CHO TEST - KHÔNG PHẢI VĂN BẢN PHÁP LUẬT THẬT
Luật số: 04/2096/QH99
LUẬT
SỬA ĐỔI, BỔ SUNG MỘT SỐ ĐIỀU CỦA LUẬT SỐ 02/2094/QH99
Điều 1. Sửa đổi, bổ sung một số điều của Luật số 02/2094/QH99
1. Sửa đổi, bổ sung khoản 1 Điều 1 như sau:
“1. Mức phí thử nghiệm là 180.000 đồng mỗi lần.”
Điều 2. Hiệu lực thi hành
Luật này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2096.
"""
ADJUST_TEXT = """VĂN BẢN GIẢ LẬP CHỈ DÙNG CHO TEST - KHÔNG PHẢI VĂN BẢN PHÁP LUẬT THẬT
Nghị quyết số: 05/2095/UBTVQH99
NGHỊ QUYẾT
VỀ ĐIỀU CHỈNH MỨC MIỄN PHÍ THỬ NGHIỆM
Điều 1. Mức miễn phí
Điều chỉnh mức thu nhập được miễn phí quy định tại khoản 2 Điều 2 của Luật Mẫu thử nghiệm số 01/2090/QH99.
Điều 2. Hiệu lực thi hành
Nghị quyết này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2095.
"""


@pytest.fixture(scope="module")
def _demo() -> Corpus:
    return build_corpus(ROOT / "data" / "manifest.jsonl")


@pytest.fixture
def demo(_demo) -> Corpus:
    return copy.deepcopy(_demo)


@pytest.fixture(scope="module")
def _rich(tmp_path_factory) -> Corpus:
    """Corpus demo cộng một luật sửa văn bản sửa đổi (bắc cầu) và một nghị quyết điều chỉnh mức tiền."""
    d = tmp_path_factory.mktemp("rich")
    lines = []
    for ln in (ROOT / "data" / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        if ln.startswith("{"):
            entry = json.loads(ln)
            lines.append(entry | {"path": str((ROOT / "data" / entry["path"]).resolve())})
    for name, title, text in (("later", "Luật sửa đổi Luật số 02/2094/QH99", LATER_TEXT),
                              ("adjust", "Nghị quyết về điều chỉnh mức miễn phí thử nghiệm", ADJUST_TEXT)):
        (d / f"{name}.txt").write_text(text, encoding="utf-8")
        lines.append({"path": str(d / f"{name}.txt"), "title": title, "legal_field": "mau"})
    manifest = "\n".join(json.dumps(x, ensure_ascii=False) for x in lines)
    (d / "manifest.jsonl").write_text(manifest, encoding="utf-8")
    c = build_corpus(d / "manifest.jsonl")
    assert {LATER, ADJUST} < set(c.docs)
    return c


@pytest.fixture
def rich(_rich) -> Corpus:
    return copy.deepcopy(_rich)


def keys(edges) -> list[tuple[str, str, str]]:
    return sorted(edge_key(e) for e in edges)


def facts(edges) -> list[tuple]:
    return sorted((*edge_key(e), e.evidence, float(e.confidence), e.method) for e in edges)


def without(corpus: Corpus, doc_id: str) -> Corpus:
    """Corpus không còn văn bản doc_id; cạnh của văn bản khác trỏ tới nó vẫn giữ nguyên."""
    c = copy.deepcopy(corpus)
    del c.docs[doc_id]
    c.chunks = {k: v for k, v in c.chunks.items() if v.doc_id != doc_id}
    c.articles = {k: v for k, v in c.articles.items() if k.split(":")[0] != doc_id}
    c.edges = [e for e in c.edges if e.src.split(":")[0] != doc_id]
    return c


async def labels(graph, node_id: str) -> set[str] | None:
    rows = await graph._read("MATCH (n:Node {id: $id}) RETURN labels(n) AS l", id=node_id)
    return set(rows[0]["l"]) if rows else None


async def fresh_snapshot(graph, corpus: Corpus, **kw):
    await wipe(graph)
    await graph.sync(corpus, **kw)
    return await snapshot(graph)


def spy_writes(graph, monkeypatch) -> list[str]:
    written, real = [], graph._write_document

    async def spy(doc_id, *a, **kw):
        written.append(doc_id)
        await real(doc_id, *a, **kw)

    monkeypatch.setattr(graph, "_write_document", spy)
    return written


# ---------------------------------------------------------------------- môi trường test
def test_target_never_defaults_to_dev_stack(monkeypatch):
    assert graph_env.target({"NEO4J_URI": "bolt://localhost:7687"}) == (graph_env.DEFAULT_URI, False)
    assert graph_env.target({"STORE_TEST_NEO4J_URI": "bolt://h:7687"}) == ("bolt://h:7687", True)
    for uri in ("bolt://localhost:7687", "bolt://localhost"):
        monkeypatch.setattr(graph_env, "URI", uri)
        monkeypatch.setattr(graph_env, "EXPLICIT", False)
        with pytest.raises(RuntimeError, match="7687"):
            graph_env.make_graph()


@pytest.mark.parametrize(("explicit", "outcome"), [
    (True, pytest.fail.Exception), (False, pytest.skip.Exception)])
def test_unreachable_neo4j_fails_only_when_explicit(monkeypatch, explicit, outcome):
    monkeypatch.setattr(graph_env, "EXPLICIT", explicit)
    monkeypatch.setattr(graph_env, "_error", lambda: "không truy cập được")
    with pytest.raises(outcome, match="không truy cập được"):
        graph_env.require_neo4j()


# ---------------------------------------------------------------------- nạp
async def test_sync_writes_exactly_the_corpus_edges(neo4j_graph, demo):
    stats = await neo4j_graph.sync(demo)
    assert stats["changed_documents"] == stats["documents"] == len(demo.docs)
    assert stats["edges"] == len(demo.edges) and stats["uncertain_edges"] == 0
    usable, pending = await neo4j_graph.all_edges()
    assert facts(usable) == facts(demo.edges) and pending == []
    assert await neo4j_graph.document_ids() == set(demo.docs)
    versions = await neo4j_graph._read(
        "MATCH (v:Version)-[:PHIEN_BAN_CUA]->(p:Provision) RETURN v.id AS v, p.id AS p")
    expected = {(c.chunk_id, c.provision_id) for c in demo.chunks.values()}
    assert {(r["v"], r["p"]) for r in versions} == expected


async def test_second_sync_changes_nothing(neo4j_graph, demo, monkeypatch):
    await neo4j_graph.sync(demo)
    before = await snapshot(neo4j_graph)
    written = spy_writes(neo4j_graph, monkeypatch)
    stats = await neo4j_graph.sync(demo)
    assert stats["changed_documents"] == stats["removed_documents"] == 0 and written == []
    assert await snapshot(neo4j_graph) == before


async def test_changed_document_is_the_only_one_rewritten(neo4j_graph, demo, monkeypatch):
    await neo4j_graph.sync(demo)
    changed = copy.deepcopy(demo)
    changed.docs[DECREE].title = "Nghị định đã đổi tên"
    changed.edges = [e for e in changed.edges if e.src != f"{DECREE}:D2"]
    written = spy_writes(neo4j_graph, monkeypatch)
    assert (await neo4j_graph.sync(changed))["changed_documents"] == 1
    assert written == [DECREE]
    usable, _ = await neo4j_graph.all_edges()
    assert facts(usable) == facts(changed.edges)
    assert await snapshot(neo4j_graph) == await fresh_snapshot(neo4j_graph, changed)


async def test_provision_that_becomes_a_point_is_relabelled(neo4j_graph, demo):
    """Điều khoản không còn chunk riêng nhưng vẫn là nguồn của một cạnh: graph phải như khi dựng mới."""
    pid = f"{BASE}:D2:K3"
    assert any(e.src == pid for e in demo.edges)
    await neo4j_graph.sync(demo)
    merged = copy.deepcopy(demo)
    merged.chunks = {k: c for k, c in merged.chunks.items() if c.provision_id != pid}
    await neo4j_graph.sync(merged)
    assert await snapshot(neo4j_graph) == await fresh_snapshot(neo4j_graph, merged)


async def test_removed_document_is_pruned_and_reconnects(neo4j_graph, demo):
    await neo4j_graph.sync(demo)
    full = await snapshot(neo4j_graph)
    smaller = without(demo, BASE)
    stats = await neo4j_graph.sync(smaller)
    assert stats["removed_documents"] == 1 and stats["changed_documents"] == 0
    assert await neo4j_graph.document_ids() == set(smaller.docs)
    # Còn văn bản khác trỏ tới: giữ nút, chỉ là chưa có nội dung. Không ai trỏ tới: xóa.
    assert await labels(neo4j_graph, f"{BASE}:D2:K1") == {"Node", "Unresolved"}
    assert await labels(neo4j_graph, BASE) is None and await labels(neo4j_graph, f"{BASE}:D4") is None
    assert facts((await neo4j_graph.all_edges())[0]) == facts(smaller.edges)
    pruned = await snapshot(neo4j_graph)
    assert pruned == await fresh_snapshot(neo4j_graph, smaller)
    # Nạp lại văn bản: các cạnh cũ tự nối vào, graph như ban đầu.
    assert (await neo4j_graph.sync(demo))["changed_documents"] == 1
    assert "Provision" in await labels(neo4j_graph, f"{BASE}:D2:K1")
    assert await snapshot(neo4j_graph) == full


async def test_removed_document_node_keeps_no_stale_metadata(neo4j_graph, demo):
    """Nút văn bản bị gỡ nhưng còn được trỏ tới không giữ tên, trạng thái cũ."""
    demo.edges.append(Edge(AMEND, BASE, EdgeType.DAN_CHIEU, evidence="x"))
    await neo4j_graph.sync(demo)
    smaller = without(demo, BASE)
    await neo4j_graph.sync(smaller)
    assert await labels(neo4j_graph, BASE) == {"Node", "Unresolved"}
    assert await snapshot(neo4j_graph) == await fresh_snapshot(neo4j_graph, smaller)


async def test_no_prune_keeps_missing_documents(neo4j_graph, demo):
    await neo4j_graph.sync(demo)
    before = await snapshot(neo4j_graph)
    stats = await neo4j_graph.sync(without(demo, BASE), prune=False)
    assert stats["removed_documents"] == 0
    assert await snapshot(neo4j_graph) == before


async def test_empty_corpus_is_refused(neo4j_graph, demo):
    await neo4j_graph.sync(demo)
    before = await snapshot(neo4j_graph)
    with pytest.raises(ValueError, match="corpus rỗng"):
        await neo4j_graph.sync(Corpus())
    assert await snapshot(neo4j_graph) == before


async def test_old_schema_is_wiped_and_rebuilt(neo4j_graph, demo):
    await neo4j_graph.sync(demo)
    expected = await snapshot(neo4j_graph)
    await neo4j_graph._auto("MATCH (m:GraphMeta) SET m.schema = -1")
    await neo4j_graph._auto("CREATE (:VanBanCu {id: 'mô hình cũ'})")
    assert (await neo4j_graph.sync(demo))["changed_documents"] == len(demo.docs)
    assert await snapshot(neo4j_graph) == expected
    # Graph của công cụ khác, không có GraphMeta (như scripts/export_neo4j.py cũ): cũng dựng lại.
    await neo4j_graph._auto("MATCH (m:GraphMeta) DELETE m")
    await neo4j_graph.sync(demo)
    assert await snapshot(neo4j_graph) == expected


@pytest.mark.parametrize("fail_at", ["document", "relabel"])
async def test_interrupted_sync_is_completed(neo4j_graph, demo, monkeypatch, fail_at):
    expected = await fresh_snapshot(neo4j_graph, demo)
    await wipe(neo4j_graph)
    real = neo4j_graph._write_document

    async def broken_relabel():
        raise RuntimeError("tiến trình chết")

    async def broken_document(doc_id, *a, **kw):
        if doc_id == AMEND:
            raise RuntimeError("tiến trình chết")
        await real(doc_id, *a, **kw)

    with monkeypatch.context() as m:
        if fail_at == "relabel":
            m.setattr(neo4j_graph, "_relabel", broken_relabel)
        else:
            m.setattr(neo4j_graph, "_write_document", broken_document)
        with pytest.raises(RuntimeError, match="tiến trình chết"):
            await neo4j_graph.sync(demo)

    async def dirty():
        return (await neo4j_graph._read("MATCH (m:GraphMeta) RETURN m.dirty AS d"))[0]["d"]

    assert await dirty() is True and await snapshot(neo4j_graph) != expected
    stats = await neo4j_graph.sync(demo)
    assert stats["changed_documents"] == (0 if fail_at == "relabel" else 2)
    assert await dirty() is False and await snapshot(neo4j_graph) == expected


async def test_concurrent_syncs_do_not_duplicate_edges(neo4j_graph, demo):
    """Nhiều replica khởi động cùng lúc trên Neo4j hoàn toàn mới (chưa có cả constraint)."""
    expected = await fresh_snapshot(neo4j_graph, demo)
    other = graph_env.make_graph()
    try:
        for _ in range(5):
            await wipe(neo4j_graph)
            for r in await neo4j_graph._read("SHOW CONSTRAINTS YIELD name"):
                await neo4j_graph._auto(f"DROP CONSTRAINT {r['name']} IF EXISTS")
            await asyncio.gather(neo4j_graph.sync(demo), other.sync(demo))
            assert await snapshot(neo4j_graph) == expected
    finally:
        await other.close()


# ---------------------------------------------------------------------- duyệt cạnh
async def test_uncertain_edges_need_approval(neo4j_graph, demo):
    unsure = Edge(f"{AMEND}:D1:K1", f"{BASE}:D4", EdgeType.SUA_DOI_BO_SUNG, evidence="Sửa đổi Điều 4",
                  confidence=0.4)
    wrong = Edge(f"{AMEND}:D2", f"{BASE}:D2:K2", EdgeType.DAN_CHIEU, confidence=0.3)
    unresolved = Edge(f"{AMEND}:D1:K2", "?khoản 1 Điều 9", EdgeType.BAI_BO, confidence=0.2)
    demo.uncertain_edges = [unsure, wrong, unresolved]
    stats = await neo4j_graph.sync(demo)
    assert stats["uncertain_edges"] == 2  # đích chưa xác định không vào graph

    async def dan_chieu_of_wrong():
        return keys((await neo4j_graph.expansion([wrong.src])).edges)

    assert keys(await neo4j_graph.pending_edges()) == keys([unsure, wrong])
    assert facts((await neo4j_graph.all_edges())[0]) == facts(demo.edges)
    assert await neo4j_graph.amendment_chain(f"{BASE}:D4") == [] and await dan_chieu_of_wrong() == []

    decisions = {edge_key(unsure): True, edge_key(wrong): False}
    await neo4j_graph.apply_reviews(decisions | {("x", "y", "DAN_CHIEU"): True, ("x", "y", "KHONG_CO"): True})
    assert await neo4j_graph.pending_edges() == []
    chain = await neo4j_graph.amendment_chain(f"{BASE}:D4")
    assert [(c.edge.src, c.edge.method, c.edge.confidence, c.depth) for c in chain] == [
        (unsure.src, "review", 1.0, 1)]
    assert await dan_chieu_of_wrong() == []
    usable, pending = await neo4j_graph.all_edges()
    memory = copy.deepcopy(demo)
    apply_edge_reviews(memory, decisions)
    assert facts(usable) == facts(memory.edges) and pending == []

    # Dựng lại từ đầu (mất volume Neo4j) với quyết định lưu ở Postgres: kết quả như cũ.
    await wipe(neo4j_graph)
    await neo4j_graph.sync(demo, reviews=decisions)
    assert facts((await neo4j_graph.all_edges())[0]) == facts(memory.edges)
    assert await neo4j_graph.pending_edges() == []
    # Văn bản nguồn được ghi lại, và khi không văn bản nào đổi.
    demo.docs[AMEND].title += " (bản mới)"
    assert (await neo4j_graph.sync(demo, reviews=decisions))["changed_documents"] == 1
    assert facts((await neo4j_graph.all_edges())[0]) == facts(memory.edges)


async def test_rejecting_a_certain_edge_removes_it(neo4j_graph, demo):
    await neo4j_graph.sync(demo)
    victim = next(e for e in demo.edges if e.type == EdgeType.SUA_DOI_BO_SUNG)
    assert await neo4j_graph.amendment_chain(victim.dst)
    await neo4j_graph.sync(demo, reviews={edge_key(victim): False})  # quyết định mới, văn bản không đổi
    assert await neo4j_graph.amendment_chain(victim.dst) == []
    assert keys((await neo4j_graph.all_edges())[0]) == keys(e for e in demo.edges if e != victim)
    assert await neo4j_graph.has_edge(edge_key(victim))  # vẫn duyệt lại được
    await neo4j_graph.apply_reviews({edge_key(victim): True})
    assert facts((await neo4j_graph.all_edges())[0]) == facts(demo.edges)


async def test_has_edge(neo4j_graph, demo):
    await neo4j_graph.sync(demo)
    e = demo.edges[0]
    assert await neo4j_graph.has_edge(edge_key(e))
    assert not await neo4j_graph.has_edge((e.src, e.dst, "BAI_BO"))
    assert not await neo4j_graph.has_edge((e.src, e.dst, "DINH_NGHIA]->() DETACH DELETE r //"))


# ---------------------------------------------------------------------- đọc: giống hệt bản trong bộ nhớ
async def test_amendment_chain_equals_memory(neo4j_graph, rich):
    await neo4j_graph.sync(rich)
    amended = {e.dst for e in rich.edges if e.type in AMEND_TYPES}
    # Thêm Điều và văn bản chứa điều khoản bị sửa, điều khoản con, và nơi không có sửa đổi.
    probes = (amended | {":".join(d.split(":")[:i]) for d in amended for i in (1, 2)}
              | {f"{d}:a" for d in amended} | {c.provision_id for c in rich.chunks.values()})
    found = 0
    for pid in sorted(probes):
        expected = amendment_chain_memory(rich.edges, pid)
        assert await neo4j_graph.amendment_chain(pid) == expected, pid
        found += bool(expected)
        assert await neo4j_graph.amendment_chain(pid, max_depth=1) == [c for c in expected if c.depth == 1]
    assert found >= len(amended)
    chain = await neo4j_graph.amendment_chain(f"{BASE}:D2:K1")
    assert [(c.edge.src, c.depth) for c in chain] == [(f"{AMEND}:D1:K1", 1), (f"{LATER}:D1:K1", 2)]  # bắc cầu


@pytest.mark.parametrize("as_of", [date(2026, 12, 16), date(2092, 6, 1), date(2095, 6, 1), date(2097, 1, 1)])
async def test_expansion_equals_memory(neo4j_graph, rich, as_of):
    await neo4j_graph.sync(rich)
    hits = [ScoredChunk(c, 1.0 - i / 100) for i, c in enumerate(rich.valid_chunks(as_of))]
    assert hits
    for group in [*([h] for h in hits), hits]:
        view = await neo4j_graph.expansion(h.chunk.provision_id for h in group)
        assert (expand_one_hop(rich, group, as_of, max_extra=50, graph=view)
                == expand_one_hop(rich, group, as_of, max_extra=50))
        defs = await neo4j_graph.definitions(h.chunk.doc_id for h in group)
        q = "Người lao động và người sử dụng lao động có nghĩa vụ gì?"
        assert (expand_definitions(rich, q, group, as_of, max_extra=9, graph=defs)
                == expand_definitions(rich, q, group, as_of, max_extra=9))


async def test_expansion_parity_is_not_vacuous(neo4j_graph, rich):
    await neo4j_graph.sync(rich)
    as_of = date(2092, 6, 1)

    def hit(pid):
        return ScoredChunk(rich.chunks_for_provision(pid, as_of)[0], 1.0)

    base = [hit(f"{BASE}:D2:K2")]
    view = await neo4j_graph.expansion([f"{BASE}:D2:K2"])
    assert DECREE in {s.chunk.doc_id for s in expand_one_hop(rich, base, as_of, graph=view)}
    view = await neo4j_graph.expansion([f"{BASE}:D3"])
    assert len(expand_one_hop(rich, [hit(f"{BASE}:D3")], as_of, graph=view)) > 1
    blld = [hit(f"{BLLD}:D35:K1")]
    extra = expand_definitions(rich, "người sử dụng lao động", blld, as_of,
                               graph=await neo4j_graph.definitions([BLLD]))
    assert [e.chunk.provision_id for e in extra] == [f"{BLLD}:D3:K2"]
    assert (await neo4j_graph.expansion([])).edges == []


async def test_amount_adjustments_equal_memory(neo4j_graph, rich):
    await neo4j_graph.sync(rich)
    pids = sorted({c.provision_id for c in rich.chunks.values()})
    for as_of in (date(2092, 6, 1), date(2097, 1, 1)):
        for group in [*([p] for p in pids), pids]:
            view = await neo4j_graph.adjustments(group)
            expected = amount_adjustments(rich, group, as_of)
            assert amount_adjustments(rich, group, as_of, graph=view) == expected, group
    view = await neo4j_graph.adjustments([f"{BASE}:D2:K2"])
    found = amount_adjustments(rich, [f"{BASE}:D2:K2"], date(2097, 1, 1), graph=view)
    assert [a.doc_id for a in found] == [ADJUST]


# ---------------------------------------------------------------------- mô hình nút (SCHEMA_VERSION 2)
async def test_real_sub_provision_and_broken_reference_have_different_labels(neo4j_graph, demo):
    """Dẫn chiếu tới điểm có thật (chunk nguyên khoản) là :SubProvision; tới chỗ không có trong luật là :Unresolved."""
    src = f"{DECREE}:D2"
    whole = next(c for c in demo.chunks.values() if c.doc_id == BASE and c.chunk_id == c.provision_id
                 and c.chunk_id.count(":K") == 1)
    whole.text = "Gồm:\na) Một;\nb) Hai."
    real, broken = f"{whole.provision_id}:b", f"{whole.provision_id}:x"
    demo.edges += [Edge(src, real, EdgeType.DAN_CHIEU), Edge(src, broken, EdgeType.DAN_CHIEU)]
    await neo4j_graph.sync(demo)
    assert "SubProvision" in await labels(neo4j_graph, real)
    assert "Unresolved" not in await labels(neo4j_graph, real)
    assert "Unresolved" in await labels(neo4j_graph, broken)
    assert "SubProvision" not in await labels(neo4j_graph, broken)


async def test_amended_article_text_is_a_version_not_an_article(neo4j_graph, demo):
    demo.articles[f"{BASE}:D1@{AMEND}"] = "Điều 1. Toàn văn sau khi sửa"
    await neo4j_graph.sync(demo)
    rows = await neo4j_graph._read("MATCH (a:Article) RETURN a.id AS id, a.number AS n")
    assert {r["id"] for r in rows} >= {a for a in demo.articles if "@" not in a}
    assert not [r["id"] for r in rows if "@" in r["id"]]
    assert all(r["n"] for r in rows)


async def test_version_head_is_the_start_of_its_text(neo4j_graph, demo):
    await neo4j_graph.sync(demo)
    rows = await neo4j_graph._read("MATCH (v:Version) RETURN v.id AS id, v.head AS head")
    assert {r["id"]: r["head"] for r in rows} == {k: c.text[:80] for k, c in demo.chunks.items()}


# ---------------------------------------------------------------------- scripts/graph_quality.py
def quality_checks(names: set[str]) -> dict[str, int]:
    from neo4j import GraphDatabase

    from scripts.graph_quality import CHECKS, eval_against_truth

    with GraphDatabase.driver(graph_env.URI, auth=(graph_env.USER, graph_env.PASSWORD),
                              notifications_min_severity="OFF") as driver:
        def run(q, **kw):
            return [r.data() for r in driver.execute_query(q, kw).records]

        eval_against_truth(run, [f"{AMEND}|{BASE}|amends"])
        found = {n: run(q, asof=date(2096, 1, 1))[0]["bad"] or 0 for n, _, q in CHECKS}
    assert names <= set(found)
    return found


async def test_quality_checks_catch_planted_defects(neo4j_graph, demo):
    """Phép kiểm chỉ có ích nếu nó báo khi graph sai: cấy từng lỗi rồi so số vi phạm trước và sau."""
    names = {"version_interval", "version_overlap", "dangling_reference", "self_loops", "action_rank", "domain_range"}
    await neo4j_graph.sync(demo)
    before = await asyncio.to_thread(quality_checks, names)
    a, b = [c for c in demo.chunks.values() if c.doc_id == BASE and c.valid_to is None][:2]
    a.valid_from, a.valid_to = date(2095, 1, 1), date(2094, 1, 1)
    twin = copy.deepcopy(b)
    twin.chunk_id += "@x"
    demo.chunks[twin.chunk_id] = twin
    demo.edges += [Edge(f"{DECREE}:D2", f"{BASE}:D999", EdgeType.DAN_CHIEU), Edge(DECREE, BASE, EdgeType.THAY_THE),
                   Edge(f"{BASE}:D1", f"{BASE}:D1", EdgeType.DAN_CHIEU),
                   Edge(f"{BASE}:D1", "term:x", EdgeType.DAN_CHIEU)]
    await neo4j_graph.sync(demo)
    after = await asyncio.to_thread(quality_checks, names)
    assert {n for n in names if after[n] <= before[n]} == set()
