"""scripts/load_corpus.py (kiểm tra an toàn, CLI) và apps/api/jobs.load_public_corpus — không cần Postgres thật."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from core.corpus import Corpus
from core.ingest.update_job import CorpusDiff
from core.models import DocType, Document, ValidityStatus
from scripts import load_corpus as lc


def corpus_with(*doc_ids: str) -> Corpus:
    c = Corpus()
    for d in doc_ids:
        c.docs[d] = Document(doc_id=d, title=d, doc_type=DocType.LUAT, status=ValidityStatus.CON_HIEU_LUC,
                             legal_field="", source_url="")
    return c


def test_safety_check():
    old = corpus_with(*[f"d{i}" for i in range(10)])
    lc.safety_check(old, corpus_with(*[f"d{i}" for i in range(9)]), min_docs=1, max_removed_ratio=0.2, prune=True)
    with pytest.raises(lc.UnsafeLoad, match="sẽ xóa 3/10"):
        lc.safety_check(old, corpus_with("d0", "d1", "d2", "d3", "d4", "d5", "d6"), min_docs=1,
                        max_removed_ratio=0.2, prune=True)
    # Không prune thì không xóa gì -> cho qua
    lc.safety_check(old, corpus_with("d0"), min_docs=1, max_removed_ratio=0.2, prune=False)
    with pytest.raises(lc.UnsafeLoad, match="min-docs"):
        lc.safety_check(Corpus(), Corpus(), min_docs=1, max_removed_ratio=0.2, prune=True)
    # Kho trống (lần nạp đầu): không xét tỷ lệ xóa
    lc.safety_check(Corpus(), corpus_with("a"), min_docs=1, max_removed_ratio=0.2, prune=True)


def test_main_missing_corpus(tmp_path, capsys):
    assert lc.main(["--corpus", str(tmp_path / "nope.json")]) == 1
    assert "không thấy corpus" in capsys.readouterr().err


def test_main_runs_load_and_notifies(tmp_path, monkeypatch, capsys):
    path = tmp_path / "c.json"
    corpus_with("a", "b").save(path)
    seen = {}

    async def fake_load(corpus, dsn, graph, **kw):
        seen.update(kw, dsn=dsn, docs=sorted(corpus.docs), graph=graph)
        diff = CorpusDiff(added_docs=["b"], changed_docs=["b"])
        return {"loaded": {"documents": 2}, "totals": {"documents": 2}, "diff": {"added_docs": ["b"]}, "_diff": diff}

    notified = []
    closed = []

    class FakeGraph:
        async def close(self):
            closed.append(True)

    fake_graph = FakeGraph()
    monkeypatch.setattr(lc, "load", fake_load)
    monkeypatch.setattr(lc.Neo4jGraph, "from_env", lambda settings: fake_graph)
    monkeypatch.setattr(lc, "notify", lambda diff, url: notified.append((diff.added_docs, url)) or 1)
    monkeypatch.setenv("DATABASE_URL", "postgresql://x@h/db")
    monkeypatch.setenv("REDIS_URL", "redis://r:6379/0")
    assert lc.main(["--corpus", str(path), "--reembed", "--no-prune"]) == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["notified"] == 1 and out["diff"] == {"added_docs": 1}
    assert seen["dsn"] == "postgresql://x@h/db" and seen["docs"] == ["a", "b"]
    assert seen["reembed"] is True and seen["prune"] is False and seen["migrate"] is True
    assert seen["graph"] is fake_graph and closed == [True]
    assert notified == [(["b"], "redis://r:6379/0")]

    notified.clear()
    assert lc.main(["--corpus", str(path), "--no-notify"]) == 0
    assert not notified


def test_main_unsafe_returns_1(tmp_path, monkeypatch, capsys):
    path = tmp_path / "c.json"
    corpus_with("a").save(path)

    async def boom(*a, **k):
        raise lc.UnsafeLoad("sẽ xóa 9/10 văn bản")

    monkeypatch.setattr(lc, "load", boom)
    monkeypatch.setenv("DATABASE_URL", "postgresql://x@h/db")
    assert lc.main(["--corpus", str(path)]) == 1
    assert "DỪNG" in capsys.readouterr().err


def test_notify_skips_empty_diff():
    assert lc.notify(CorpusDiff(), "redis://localhost:1/0") == 0
    assert lc.notify(CorpusDiff(added_docs=["a"]), "") == 0


def test_jobs_daily_corpus_from_postgres(monkeypatch, tmp_path):
    from apps.api import jobs
    from apps.api.settings import Settings
    from core.store import postgres

    closed = []

    class Pool:
        async def close(self):
            closed.append(True)

    async def fake_pool(dsn, **kw):
        assert dsn == "postgresql://u@h/prod"
        return Pool()

    async def fake_load(pool):
        return corpus_with("pg-doc")

    monkeypatch.setattr(postgres, "create_pool", fake_pool)
    monkeypatch.setattr(postgres, "load_corpus_from_postgres", fake_load)
    s = Settings(CORPUS_SOURCE="postgres", DATABASE_URL="postgresql://u@h/prod", CORPUS_PATH=str(tmp_path / "x"))
    c = asyncio.run(jobs.load_public_corpus(s))
    assert list(c.docs) == ["pg-doc"] and closed == [True]

    f = tmp_path / "corpus.json"
    corpus_with("file-doc").save(f)
    c = asyncio.run(jobs.load_public_corpus(Settings(CORPUS_SOURCE="file", CORPUS_PATH=str(f))))
    assert list(c.docs) == ["file-doc"]
    assert not asyncio.run(jobs.load_public_corpus(Settings(CORPUS_PATH=str(Path(tmp_path) / "none.json")))).docs


def test_make_embedder_kinds(monkeypatch):
    from core.retrieval.dense import TEIEmbedder
    from core.store.postgres import EMBED_DIM, PaddedEmbedder, make_embedder, pad_embedder

    class S:
        EMBEDDER = "hashing"
        TEI_EMBED_URL = "http://tei:80"

    assert isinstance(make_embedder(S()), PaddedEmbedder)
    S.EMBEDDER = "tei"
    assert isinstance(make_embedder(S()), TEIEmbedder)

    class Fake:
        dim = EMBED_DIM

    f = Fake()
    assert pad_embedder(f) is f
    import core.retrieval.local_models as lm

    monkeypatch.setattr(lm, "SentenceTransformerEmbedder", lambda: f)
    S.EMBEDDER = "st"
    assert make_embedder(S()) is f
