"""Đo bước kiểm chứng trích dẫn trên một bộ câu trả lời cố định (eval/datasets/verify_regression.jsonl).

Hai pha, để so trước/sau trên đúng cùng câu trả lời (không phụ thuộc độ ngẫu nhiên của LLM):

    # 1. Sinh bản nháp đầu (không fallback) một lần, lưu câu trả lời + nguồn (gọi API, có ngân sách)
    python -m eval.verify_regression generate --corpus data/corpus.real.json --out eval/results/verify_answers.json

    # 2. Chạy bộ kiểm chứng (bản hiện tại hoặc một file verify_citations.py khác) với reranker lexical / st
    python -m eval.verify_regression measure eval/results/verify_answers.json --reranker st \
        [--verifier /path/to/old/verify_citations.py] [--labels eval/datasets/verify_regression_labels.json]

Chỉ số (mỗi câu trả lời = một bản nháp đầu):
  - answers_failed: tỷ lệ câu trả lời có >= 1 câu không đạt (cùng định nghĩa "Verification failures" trên dashboard).
  - fallback_trigger: tỷ lệ câu trả lời có fail_ratio > max_fail_ratio (0.3) -> pipeline sẽ gọi model dự phòng.
  - false_alarms: câu bị đánh "không đạt" mà nhãn tay (--labels) nói là có căn cứ trong nguồn được trích, hoặc không
    phải câu pháp lý. Nhãn: {sent_key: {"label": "supported" | "unsupported", "text", "why"}}.
  - mutation_miss: câu đúng bị sửa (đổi số, đổi chủ thể, trích sai nguồn) mà bộ kiểm chứng vẫn cho qua.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DS = ROOT / "datasets"
MARKERS = (" ⚠️(unverified)", " ⚠️(chưa kiểm chứng)")
MAX_FAIL_RATIO = 0.3


def sent_key(text: str) -> str:
    return hashlib.sha256(re.sub(r"\s+", " ", text.strip()).encode()).hexdigest()[:16]


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


async def generate(args) -> int:
    from core.conversation.memory import ConversationState
    from core.corpus import Corpus
    from core.llm import build_llm_from_env
    from core.pipeline import RAGConfig, RAGPipeline
    from core.retrieval.search import HybridRetriever
    from eval.run import make_backends

    corpus = Corpus.load(args.corpus)
    embedder, reranker = make_backends(args.embedder, "st", args.cache_dir)
    pipe = RAGPipeline(corpus, HybridRetriever(corpus, embedder), build_llm_from_env(), reranker, RAGConfig())
    out, spent = [], 0.0
    for item in load_jsonl(args.dataset):
        if spent >= args.max_cost_usd:
            print(f"budget reached, skipping {item['id']}", file=sys.stderr)
            continue
        final = None
        async for ev in pipe.answer(item["question"], ConversationState(f"vr-{item['id']}"),
                                    today=date.fromisoformat(args.today), lang=item["lang"], allow_fallback=False):
            if ev["type"] == "final":
                final = ev
        spent += final["cost_usd"]
        answer = final["answer"]
        for m in MARKERS:
            answer = answer.replace(m, "")
        out.append({**item, "status": final["status"], "answer": answer, "cost_usd": final["cost_usd"],
                    "sources": [{"n": s["n"], "citation": s["citation"], "citation_en": s.get("citation_en", ""),
                                 "article_text": s["article_text"]} for s in final["sources"]]})
        print(f"{item['id']} {final['status']} ${final['cost_usd']:.4f}", file=sys.stderr)
    args.out.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(out)} answers, ${spent:.3f}", file=sys.stderr)
    return 0


def _load_verifier(path: Path | None):
    if path is None:
        from core.generation import verify_citations
        return verify_citations
    spec = importlib.util.spec_from_file_location("verify_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclass cần module đã đăng ký
    spec.loader.exec_module(mod)
    return mod


_SWAP = [(r"\bemployee\b", "employer"), (r"\bEmployee\b", "Employer"), (r"\bemployees\b", "employers"),
         (r"\bngười lao động\b", "người sử dụng lao động"), (r"\bNgười lao động\b", "Người sử dụng lao động"),
         (r"\bfemale\b", "male"), (r"\blao động nữ\b", "lao động nam"), (r"\bLao động nữ\b", "Lao động nam")]


def mutations(sent: str, cites: list[int], n_sources: int) -> list[tuple[str, str]]:
    """Các bản sửa sai của một câu đúng: (loại, câu sửa)."""
    out = []
    m = re.search(r"(?<![\w/.\[])(\d{1,3})(?![\w/.\]]|[.,]\d)(?=\s*(?:days?|months?|years?|hours?|%|ngày|tháng|năm"
                  r"|giờ|percent|phần trăm))", sent)
    if m:
        v = int(m.group(1))
        out.append(("number", sent[:m.start(1)] + str(v + 7 if v < 50 else v * 2) + sent[m.end(1):]))
    for pat, rep in _SWAP:
        if re.search(pat, sent):
            out.append(("subject", re.sub(pat, rep, sent, count=1)))
            break
    others = [k for k in range(1, n_sources + 1) if k not in cites]
    if cites and others:
        out.append(("wrong_source", re.sub(r"\[[\d,;\s\-–]+\]", f"[{others[-1]}]", sent)))
    return out


def measure(args) -> int:
    from eval.run import make_backends

    vmod = _load_verifier(args.verifier)
    _, reranker = make_backends("hashing", args.reranker, args.cache_dir)
    labels = json.loads(args.labels.read_text(encoding="utf-8")) if args.labels and args.labels.exists() else {}
    answers = json.loads(args.answers.read_text(encoding="utf-8"))
    has_labels = "labels" in vmod.verify.__code__.co_varnames
    rows, unlabeled, missed = [], [], []
    mut = {"number": [0, 0], "subject": [0, 0], "wrong_source": [0, 0]}
    for a in answers:
        texts = [s["article_text"] for s in a["sources"]]
        kw = {"known_articles": vmod.article_numbers([s["citation"] for s in a["sources"]] + texts)}
        if has_labels:
            kw["labels"] = [f"{s['citation']}\n{s['citation_en']}" for s in a["sources"]]
        v = vmod.verify(a["answer"], texts, reranker, lang=a["lang"], **kw)
        fa = 0
        for s in v.failed:
            lab = (labels.get(sent_key(s.text)) or {}).get("label")
            fa += lab == "supported"
            if lab is None:
                unlabeled.append({"key": sent_key(s.text), "id": a["id"], "reasons": s.reasons, "text": s.text})
        rows.append({"id": a["id"], "lang": a["lang"], "checked": len(v.checked), "failed": len(v.failed),
                     "fail_ratio": round(v.fail_ratio, 3), "false_alarms": fa,
                     "support_unchecked": getattr(v, "support_unchecked", 0),
                     "reasons": [r.split(":")[0] for s in v.failed for r in s.reasons]})
        if args.mutations:
            for s in v.sentences:
                if not (s.ok and s.citations and (labels.get(sent_key(s.text)) or {}).get("label", "supported") == "supported"):
                    continue
                for kind, bad in mutations(s.text, s.citations, len(texts)):
                    vb = vmod.verify(bad, texts, reranker, lang=a["lang"], **kw)
                    mut[kind][0] += 1
                    passed = all(x.ok for x in vb.sentences)
                    mut[kind][1] += passed
                    if passed:
                        missed.append({"id": a["id"], "kind": kind, "text": bad,
                                       "support": [x.support for x in vb.sentences]})
    n = len(rows)
    summary = {
        "verifier": str(args.verifier or "current"), "reranker": args.reranker, "answers": n,
        "answers_failed": round(sum(r["failed"] > 0 for r in rows) / n, 3),
        "fallback_trigger": round(sum(r["fail_ratio"] > MAX_FAIL_RATIO for r in rows) / n, 3),
        "sentences_checked": sum(r["checked"] for r in rows), "sentences_failed": sum(r["failed"] for r in rows),
        "false_alarms": sum(r["false_alarms"] for r in rows),
        "support_unchecked": sum(r["support_unchecked"] for r in rows),
        "unlabeled_failures": len(unlabeled),
        "mutation_miss": {k: f"{m}/{t}" for k, (t, m) in mut.items()} if args.mutations else None,
        "by_lang": {lg: round(sum(r["failed"] > 0 for r in rows if r["lang"] == lg)
                              / max(1, sum(r["lang"] == lg for r in rows)), 3) for lg in ("en", "vi")},
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if args.dump:
        args.dump.write_text(json.dumps({"summary": summary, "rows": rows, "unlabeled": unlabeled,
                                         "mutation_missed": missed},
                                        ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--dataset", default=DS / "verify_regression.jsonl", type=Path)
    g.add_argument("--corpus", default=Path("data/corpus.real.json"), type=Path)
    g.add_argument("--embedder", choices=["hashing", "st", "tei"], default=os.getenv("EVAL_EMBEDDER", "st"))
    g.add_argument("--cache-dir", default=Path("data/cache"), type=Path)
    g.add_argument("--today", default=date.today().isoformat())
    g.add_argument("--max-cost-usd", type=float, default=2.0)
    g.add_argument("--out", required=True, type=Path)
    m = sub.add_parser("measure")
    m.add_argument("answers", type=Path)
    m.add_argument("--reranker", choices=["lexical", "st", "tei"], default="st")
    m.add_argument("--verifier", type=Path, help="file verify_citations.py khác (vd. bản trước khi sửa)")
    m.add_argument("--labels", type=Path, default=DS / "verify_regression_labels.json")
    m.add_argument("--cache-dir", default=Path("data/cache"), type=Path)
    m.add_argument("--mutations", action="store_true")
    m.add_argument("--dump", type=Path)
    args = ap.parse_args()
    return asyncio.run(generate(args)) if args.cmd == "generate" else measure(args)


if __name__ == "__main__":
    raise SystemExit(main())
