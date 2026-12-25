"""Neo4j thật cho test (tests/store/, tests/api/test_graph_neo4j.py).

    docker run -d --name legal-test-neo4j -p 127.0.0.1:57687:7687 \\
        -e NEO4J_AUTH=neo4j/testpassword neo4j:5-community

Đổi địa chỉ bằng STORE_TEST_NEO4J_URI / STORE_TEST_NEO4J_PASSWORD. Không kết nối được thì test bỏ qua;
nhưng nếu STORE_TEST_NEO4J_URI được đặt rõ (CI) thì test lỗi, để CI không âm thầm bỏ qua.
CẢNH BÁO: test xóa sạch graph. Cố ý không đọc NEO4J_URI của ứng dụng, và cổng 7687 (graph của stack dev)
chỉ dùng được khi đặt rõ STORE_TEST_NEO4J_URI.
"""
from __future__ import annotations

import asyncio
import functools
import os
from urllib.parse import urlsplit

import pytest

DEFAULT_URI = "bolt://localhost:57687"
USER = "neo4j"


def target(env=os.environ) -> tuple[str, bool]:
    """(uri, có đặt rõ hay không)."""
    uri = env.get("STORE_TEST_NEO4J_URI", "")
    return uri or DEFAULT_URI, bool(uri)


URI, EXPLICIT = target()
PASSWORD = os.getenv("STORE_TEST_NEO4J_PASSWORD", "testpassword")


def make_graph():
    from core.store.neo4j_graph import Neo4jGraph

    if (urlsplit(URI).port or 7687) == 7687 and not EXPLICIT:
        raise RuntimeError("test xóa sạch graph: không chạy trên cổng 7687 khi chưa đặt STORE_TEST_NEO4J_URI")
    return Neo4jGraph(URI, USER, PASSWORD)


@functools.cache
def _error() -> str | None:
    async def check():
        g = make_graph()
        try:
            await g.driver.verify_connectivity()
        finally:
            await g.close()

    from neo4j.exceptions import DriverError, Neo4jError

    try:
        asyncio.run(check())
        return None
    except (DriverError, Neo4jError, OSError) as exc:
        return f"Neo4j test không truy cập được ({URI}): {exc.__class__.__name__}: {exc}"


def require_neo4j() -> None:
    """Gọi từ fixture đồng bộ (không có event loop đang chạy)."""
    if err := _error():
        if EXPLICIT:
            pytest.fail(err, pytrace=False)
        pytest.skip(err)


async def wipe(graph) -> None:
    await graph._auto("MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 10000 ROWS")


async def snapshot(graph) -> tuple[list, list]:
    """Toàn bộ nút và cạnh (trừ GraphMeta) ở dạng so sánh được."""
    nodes = await graph._read("MATCH (n) WHERE NOT n:GraphMeta RETURN labels(n) AS l, properties(n) AS p")
    rels = await graph._read(
        "MATCH (a)-[r]->(b) RETURN a.id AS a, type(r) AS t, b.id AS b, properties(r) AS p")

    def props(p):
        return sorted((k, str(v)) for k, v in p.items())

    return (sorted((r["p"]["id"], sorted(r["l"]), props(r["p"])) for r in nodes),
            sorted((r["a"], r["t"], r["b"], props(r["p"])) for r in rels))
