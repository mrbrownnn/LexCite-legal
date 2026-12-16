"""Backend model chạy trong tiến trình. Test nhanh dùng encoder giả; test model thật đánh dấu slow
và chỉ chạy khi sentence-transformers đã cài và model đã có trong cache HuggingFace."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from core.models import Chunk, ScoredChunk
from core.retrieval.fusion import rrf
from core.retrieval.local_models import CachedReranker, SentenceTransformerEmbedder
from core.retrieval.synonyms import expand_query


class _CountingEmbedder(SentenceTransformerEmbedder):
    calls = 0

    def _encode(self, texts):
        type(self).calls += len(texts)
        return np.stack([np.full(self.dim, float(len(t)), dtype=np.float32) for t in texts])


def test_embedding_cache_roundtrip(tmp_path: Path):
    e = _CountingEmbedder(cache_dir=tmp_path)
    a = e.embed(["một", "hai ba", "một"])
    assert _CountingEmbedder.calls == 2 and a.shape == (3, 1024) and a[0][0] == 3.0
    e2 = _CountingEmbedder(cache_dir=tmp_path)  # đọc lại từ đĩa
    b = e2.embed(["hai ba", "bốn"])
    assert _CountingEmbedder.calls == 3
    assert np.allclose(b[0], a[1])
    assert list(tmp_path.glob("emb_*.npy"))


def test_cached_reranker(tmp_path: Path):
    class R:
        model_name, n = "fake", 0

        def score(self, q, texts):
            R.n += len(texts)
            return [len(t) / 10 for t in texts]

    r = CachedReranker(R(), tmp_path)
    assert r.score("q", ["ab", "abc"]) == [0.2, 0.3]
    assert CachedReranker(R(), tmp_path).score("q", ["abc", "x"]) == [0.3, 0.1]
    assert R.n == 3


def test_expand_query_colloquial():
    q = expand_query("Bán nhà đất thì nộp thuế TNCN bao nhiêu?")
    assert "chuyển nhượng bất động sản" in q and "thu nhập cá nhân" in q
    assert expand_query("Điều 35 quy định gì?") == "Điều 35 quy định gì?"


def test_rrf_weights():
    def c(i):
        return Chunk(i, i, "d", "d:D1", "t", "b", "c")
    a = [ScoredChunk(c("x"), 1)]
    b = [ScoredChunk(c("y"), 1)]
    assert rrf([a, b], weights=[1.0, 2.0])[0].chunk.chunk_id == "y"


def _model_cached(name: str) -> bool:
    if importlib.util.find_spec("sentence_transformers") is None:
        return False
    try:
        from huggingface_hub import try_to_load_from_cache
        return any(isinstance(try_to_load_from_cache(name, f), str)
                   for f in ("model.safetensors", "pytorch_model.bin"))
    except (ImportError, OSError, ValueError):
        return False


@pytest.mark.slow
@pytest.mark.skipif(not _model_cached("BAAI/bge-m3"), reason="bge-m3 chưa có trong cache")
def test_bge_m3_semantic(tmp_path: Path):
    e = SentenceTransformerEmbedder(cache_dir=tmp_path)
    v = e.embed(["nghỉ việc phải báo trước bao lâu",
                 "Người lao động có quyền đơn phương chấm dứt hợp đồng lao động nhưng phải báo trước",
                 "Thuế suất đối với thu nhập từ trúng thưởng là 10%"])
    assert abs(float(np.linalg.norm(v[0])) - 1) < 1e-3
    assert v[0] @ v[1] > v[0] @ v[2]


@pytest.mark.slow
@pytest.mark.skipif(not _model_cached("BAAI/bge-reranker-v2-m3"), reason="bge-reranker-v2-m3 chưa có trong cache")
def test_bge_reranker_scores_in_unit_interval():
    from core.retrieval.local_models import CrossEncoderReranker
    s = CrossEncoderReranker().score("nghỉ việc phải báo trước bao nhiêu ngày", [
        "Người lao động có quyền đơn phương chấm dứt hợp đồng lao động nhưng phải báo trước ít nhất 45 ngày",
        "Thuế suất thuế giá trị gia tăng là 10%"])
    assert all(0 <= x <= 1 for x in s) and s[0] > s[1]
