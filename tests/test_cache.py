import numpy as np
import pytest

from core import cache as cache_mod
from core.cache import SemanticCache


class VecEmbedder:
    """Embedding cố định theo bảng: kiểm soát chính xác cosine giữa các câu."""
    dim = 2

    def __init__(self, table: dict[str, tuple[float, float]]):
        self.table = table

    def embed(self, texts):
        out = []
        for t in texts:
            v = np.asarray(self.table[t], dtype=np.float32)
            out.append(v / np.linalg.norm(v))
        return np.stack(out)


def angle(deg: float) -> tuple[float, float]:
    r = np.deg2rad(deg)
    return float(np.cos(r)), float(np.sin(r))


@pytest.fixture
def clock(monkeypatch):
    now = [1_000_000.0]
    monkeypatch.setattr(cache_mod.time, "time", lambda: now[0])
    return now


@pytest.fixture
def emb():
    # cos(10°) ≈ 0.985, cos(20°) ≈ 0.940
    return VecEmbedder({"q": angle(0), "q-near": angle(10), "q-far": angle(20), "other": angle(90)})


def test_threshold(emb, clock):
    c = SemanticCache(emb, threshold=0.97)
    c.put("q", "2026-12-16", {"d1"}, {"answer": "A"})
    assert c.get("q", "2026-12-16") == {"answer": "A"}
    assert c.get("q-near", "2026-12-16") == {"answer": "A"}
    assert c.get("q-far", "2026-12-16") is None
    assert c.get("other", "2026-12-16") is None


def test_returns_best_match(emb, clock):
    c = SemanticCache(emb, threshold=0.9)
    c.put("q-far", "d", set(), {"answer": "far"})
    c.put("q", "d", set(), {"answer": "exact"})
    assert c.get("q-near", "d") == {"answer": "exact"}


def test_as_of_separation(emb, clock):
    c = SemanticCache(emb)
    c.put("q", "2020-12-31", {"d1"}, {"answer": "old law"})
    assert c.get("q", "2026-12-16") is None
    assert c.get("q", "2020-12-31") == {"answer": "old law"}


def test_ttl(emb, clock):
    c = SemanticCache(emb, ttl=60)
    c.put("q", "d", set(), {"answer": "A"})
    clock[0] += 59
    assert c.get("q", "d") is not None
    clock[0] += 2
    assert c.get("q", "d") is None
    c.put("other", "d", set(), {"answer": "B"})  # put dọn mục hết hạn
    assert len(c.items) == 1


def test_invalidate_docs(emb, clock):
    c = SemanticCache(emb)
    c.put("q", "d", {"45/2019/QH14", "145/2020/ND-CP"}, {"answer": "A"})
    c.put("other", "d", {"59/2020/QH14"}, {"answer": "B"})
    assert c.invalidate_docs({"145/2020/ND-CP"}) == 1
    assert c.get("q", "d") is None and c.get("other", "d") == {"answer": "B"}
    assert c.invalidate_docs({"nothing"}) == 0


def test_max_items(emb, clock):
    c = SemanticCache(emb, max_items=2)
    for q in ("q", "q-far", "other"):
        c.put(q, "d", set(), {"answer": q})
    assert len(c.items) == 2 and c.get("q", "d") is None


def test_empty_cache_does_not_embed():
    class Boom:
        dim = 2

        def embed(self, texts):
            raise AssertionError("should not embed")

    assert SemanticCache(Boom()).get("q", "d") is None


def test_scope_separates_orgs(emb, clock):
    c = SemanticCache(emb)
    org_a = "org:11111111-1111-1111-1111-111111111111:1"
    c.put("q", "d", {"u-a"}, {"answer": "private A"}, scope=org_a)
    assert c.get("q", "d") is None  # kho công khai không thấy mục của tổ chức
    assert c.get("q", "d", scope="org:22222222-2222-2222-2222-222222222222:1") is None
    assert c.get("q", "d", scope=org_a) == {"answer": "private A"}
    assert c.get("q", "d", scope=org_a[:-1] + "2") is None  # tài liệu riêng đổi phiên bản


def test_corpus_version(emb, clock):
    c = SemanticCache(emb)
    c.set_version("v1")
    c.put("q", "d", set(), {"answer": "A"})
    c.set_version("v2")
    assert c.get("q", "d") is None
    c.set_version("v1")
    assert c.get("q", "d") == {"answer": "A"}
    assert c.clear() == 1 and c.get("q", "d") is None


def test_scope_org():
    assert cache_mod.scope_org("public") is None
    assert cache_mod.scope_org("org:11111111-1111-1111-1111-111111111111:3:x") == "11111111-1111-1111-1111-111111111111"
    with pytest.raises(ValueError):
        cache_mod.scope_org("org:not-a-uuid:1")
