"""The landing hero quotes law verbatim: check apps/web/src/lib/heroDemo.json against the corpus.

data/corpus.real.json is not in git; the test skips when it is absent (CI) and runs on a machine with the corpus.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERO = ROOT / "apps" / "web" / "src" / "lib" / "heroDemo.json"
CORPUS = ROOT / "data" / "corpus.real.json"


def test_hero_demo_shape():
    data = json.loads(HERO.read_text(encoding="utf-8"))
    assert [s["n"] for s in data["sources"]] == list(range(1, len(data["sources"]) + 1))
    for s in data["sources"]:
        for lang in ("en", "vi"):
            assert s["marked"][lang], (s["n"], lang)
            assert all(0 <= i < len(s["lines"]) for i in s["marked"][lang])


@pytest.mark.skipif(not CORPUS.exists(), reason="real corpus not available")
def test_hero_quotes_are_verbatim():
    data = json.loads(HERO.read_text(encoding="utf-8"))
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    chunks = {c["provision_id"]: c for c in corpus["chunks"]}
    docs = {d["doc_id"]: d for d in corpus["docs"]}
    for s in data["sources"]:
        chunk = chunks[s["provision_id"]]
        assert chunk["text"].strip().split("\n") == s["lines"], s["provision_id"]
        assert chunk["valid_from"] == s["valid_from"]
        assert chunk["valid_to"] in (None, "None")
        assert docs[s["doc_id"]]["source_url"] == s["url"]
