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


LANDING = ROOT / "apps" / "web" / "src" / "lib" / "landingContent.json"


@pytest.mark.skipif(not CORPUS.exists(), reason="real corpus not available")
def test_landing_feature_quotes_are_verbatim():
    data = json.loads(LANDING.read_text(encoding="utf-8"))
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    chunks = {c["provision_id"]: c for c in corpus["chunks"]}
    cite = chunks[data["cite"]["provision_id"]]
    assert data["cite"]["point"] in cite["text"].split("\n")
    assert cite["breadcrumb"] == data["cite"]["breadcrumb"]
    for v in data["validity"]["versions"]:
        c = chunks[v["provision_id"]]
        assert v["text"] in c["text"].split("\n"), v["provision_id"]
        assert c["valid_from"] == v["valid_from"]
        assert (c["valid_to"] if c["valid_to"] not in (None, "None") else None) == v["valid_to"]


def test_landing_validity_dates_pick_one_version_each():
    data = json.loads(LANDING.read_text(encoding="utf-8"))["validity"]
    for day in data["dates"]:
        live = [v for v in data["versions"] if v["valid_from"] <= day and (not v["valid_to"] or day < v["valid_to"])]
        assert len(live) == 1, day
