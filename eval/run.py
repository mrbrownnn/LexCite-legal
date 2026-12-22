"""Chạy bộ đánh giá và xuất bảng kết quả.

    python -m eval.run                       # tìm kiếm + từ chối, offline (không tốn tiền)
    python -m eval.run --generate            # thêm sinh câu trả lời, trích dẫn, giám khảo LLM (gọi API)
    python -m eval.run --gate                # thoát mã 1 nếu chỉ số chính tụt dưới ngưỡng (dùng trong CI)
    python -m eval.run --lang en --golden eval/datasets/golden_en.jsonl ...   # câu hỏi tiếng Anh
    python -m eval.run --security            # thêm đánh giá prompt injection (eval/security.py), offline

Câu hỏi tiếng Anh (lang=en) đi qua bước hiểu câu hỏi offline (bảng thuật ngữ EN_VI -> truy vấn tiếng Việt) như
pipeline thật khi không có LLM. Với --gate, bộ golden_en / unanswerable_en cũng được chạy và phải đạt cùng ngưỡng.

Embedding và reranker: mặc định dùng bản giả lập offline (hashing / lexical) để chạy được mọi nơi.
Đặt --embedder tei --reranker tei (cần TEI_EMBED_URL, TEI_RERANK_URL) để đo với model thật qua TEI, hoặc
--embedder st --reranker st để chạy model thật ngay trong tiến trình (cần nhóm phụ thuộc `local-models`;
embedding được cache ở data/cache, điểm rerank cache ở data/cache/rerank_*.json để chạy lại nhanh).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
from dataclasses import replace
from datetime import date
from pathlib import Path

from core.conversation.memory import ConversationState
from core.conversation.rewrite import heuristic_understanding
from core.corpus import Corpus
from core.pipeline import RAGConfig, RAGPipeline
from core.retrieval.dense import HashingEmbedder, TEIEmbedder
from core.retrieval.rerank import LexicalReranker, TEIReranker
from core.retrieval.search import HybridRetriever
from eval.metrics import citation_pr, mean, percentile, recall_at_k, reciprocal_rank, stale_count

ROOT = Path(__file__).parent
DS = ROOT / "datasets"

ABLATIONS: list[tuple[str, dict]] = [
    ("chỉ vector", {"use_bm25": False, "use_dense": True, "use_rerank": False, "use_graph": False, "use_lookup": False}),
    ("chỉ BM25", {"use_bm25": True, "use_dense": False, "use_rerank": False, "use_graph": False, "use_lookup": False}),
    ("+ BM25 (hybrid RRF)", {"use_bm25": True, "use_dense": True, "use_rerank": False, "use_graph": False, "use_lookup": False}),
    ("+ rerank", {"use_bm25": True, "use_dense": True, "use_rerank": True, "use_graph": False, "use_lookup": False}),
    ("+ graph", {"use_bm25": True, "use_dense": True, "use_rerank": True, "use_graph": True, "use_lookup": False}),
    ("+ tra đích danh", {"use_bm25": True, "use_dense": True, "use_rerank": True, "use_graph": True, "use_lookup": True}),
]


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def as_of_of(item: dict, default: date) -> date:
    return date.fromisoformat(item["as_of"]) if item.get("as_of") else default


def plan(question: str, lang: str, today: date) -> tuple[list[str], str]:
    """(truy vấn, chuỗi tra đích danh). vi: giữ nguyên câu hỏi như trước. en: hiểu câu hỏi offline như pipeline."""
    if lang != "en":
        return [question], question
    u = heuristic_understanding(question, today)
    return RAGPipeline.queries_for(u, question), " ".join([question, *u.article_refs])


def domain_of(item: dict, corpus: Corpus) -> str:
    """Lĩnh vực của câu hỏi: trường `domain`, nếu không có thì lấy theo văn bản đầu tiên trong `relevant`
    (Document.extra["domain"] từ manifest, rồi legal_field)."""
    if item.get("domain"):
        return item["domain"]
    for rel in item.get("relevant", []):
        if (doc := corpus.docs.get(rel.split(":")[0])) is not None:
            return doc.extra.get("domain") or doc.legal_field or "-"
    return "-"


def eval_retrieval(pipe: RAGPipeline, golden: list[dict], today: date, k: int = 10, lang: str = "vi") -> dict:
    recalls, rrs, stale, by_type, misses, by_domain = [], [], 0, {}, [], {}
    for item in golden:
        as_of = as_of_of(item, today)
        queries, lookup = plan(item["question"], lang, as_of)
        hits, _ = asyncio.run(pipe.retrieve(queries, as_of, question_for_lookup=lookup))
        r = recall_at_k(hits, item["relevant"], k)
        recalls.append(r)
        rrs.append(reciprocal_rank(hits, item["relevant"]))
        stale += stale_count(hits, as_of, item.get("must_not", []))
        by_type.setdefault(item.get("type", "single"), []).append(r)
        by_domain.setdefault(domain_of(item, pipe.corpus), []).append(r)
        if r < 1:
            misses.append(item["id"] if r == 0 else f"{item['id']} (một phần)")
    return {"recall@10": mean(recalls), "mrr": mean(rrs), "stale": stale, "misses": misses,
            "by_domain": {d: {"n": len(v), "recall@10": mean(v)} for d, v in sorted(by_domain.items())},
            **{f"recall_{t}": mean(v) for t, v in by_type.items()}}


def eval_refusal(pipe: RAGPipeline, golden: list[dict], unans: list[dict], today: date, lang: str = "vi") -> dict:
    def top(q: str, as_of: date) -> float:
        queries, lookup = plan(q, lang, as_of)
        _hits, trace = asyncio.run(pipe.retrieve(queries, as_of, question_for_lookup=lookup))
        return 1.0 if trace.direct else trace.top_score

    pos = [top(g["question"], as_of_of(g, today)) for g in golden]
    neg = [top(u["question"], today) for u in unans]
    th = pipe.cfg.min_rerank_score
    out = {
        "correct_refusal": mean([s < th for s in neg]) if neg else 0.0,
        "false_refusal": mean([s < th for s in pos]) if pos else 0.0,
    }
    # Gợi ý ngưỡng: tối đa (từ chối đúng + trả lời đúng) / 2
    best = max(((mean([s < t for s in neg]) + mean([s >= t for s in pos])) / 2, t)
               for t in sorted(set(pos + neg + [th])))
    out["suggested_threshold"] = round(best[1], 4)
    # Ngưỡng an toàn: không từ chối nhầm câu nào có căn cứ, đặt giữa điểm thấp nhất của nhóm có căn cứ
    # và điểm cao nhất của nhóm không căn cứ nằm dưới nó.
    if pos:
        below = [x for x in neg if x < min(pos)]
        out["threshold_no_false_refusal"] = round((min(pos) + max(below)) / 2 if below else min(pos), 4)
        out["correct_refusal_at_safe_threshold"] = mean([x < out["threshold_no_false_refusal"] for x in neg]) \
            if neg else 0.0
    out["scores_answerable"] = sorted(round(x, 4) for x in pos)
    out["scores_unanswerable"] = sorted(round(x, 4) for x in neg)
    return out


def bench_latency(embedder, reranker, corpus: Corpus, questions: list[str], n_cands: int = 50,
                  retriever: HybridRetriever | None = None, today: date | None = None) -> dict:
    """Đo độ trễ embed một câu hỏi và rerank n_cands ứng viên (không dùng cache), cùng thời gian tìm
    BM25 + vector trong bộ nhớ (embedding câu hỏi đã có trong cache nên không tính lại)."""
    enc = getattr(embedder, "_encode", embedder.embed)
    score = getattr(reranker, "score_uncached", reranker.score)
    texts = [c.embed_text for c in list(corpus.chunks.values())[:n_cands]]
    enc([questions[0]])  # khởi động
    score(questions[0], texts[:4])
    emb_ms, rr_ms = [], []
    for q in questions:
        t0 = time.perf_counter()
        enc([q])
        emb_ms.append((time.perf_counter() - t0) * 1000)
        t0 = time.perf_counter()
        score(q, texts)
        rr_ms.append((time.perf_counter() - t0) * 1000)
    search_ms = []
    if retriever is not None:
        from core.retrieval.search import SearchFilters
        for q in questions:
            retriever.search([q], SearchFilters(as_of=today or date.today()))  # làm nóng cache embedding
            t0 = time.perf_counter()
            retriever.search([q], SearchFilters(as_of=today or date.today()))
            search_ms.append((time.perf_counter() - t0) * 1000)
    extra = {"bm25_plus_vector_search_p50_ms": percentile(search_ms, 50)} if search_ms else {}
    return {**extra, "embed_query_p50_ms": percentile(emb_ms, 50), "embed_query_p95_ms": percentile(emb_ms, 95),
            f"rerank_{n_cands}_p50_ms": percentile(rr_ms, 50), f"rerank_{n_cands}_p95_ms": percentile(rr_ms, 95)}


def make_backends(kind_embed: str, kind_rerank: str, cache_dir: Path):
    if kind_embed == "tei":
        embedder = TEIEmbedder(os.environ["TEI_EMBED_URL"])
    elif kind_embed == "st":
        from core.retrieval.local_models import SentenceTransformerEmbedder
        embedder = SentenceTransformerEmbedder(cache_dir=cache_dir)
    else:
        embedder = HashingEmbedder()
    if kind_rerank == "tei":
        reranker = TEIReranker(os.environ["TEI_RERANK_URL"])
    elif kind_rerank == "st":
        from core.retrieval.local_models import CachedReranker, CrossEncoderReranker
        reranker = CachedReranker(CrossEncoderReranker(), cache_dir)
    else:
        reranker = LexicalReranker()
    return embedder, reranker


async def eval_generation(pipe: RAGPipeline, golden: list[dict], today: date, judge: bool, lang: str = "vi",
                          max_cost_usd: float | None = None) -> dict:
    """max_cost_usd: dừng khi tổng chi phí (sinh + giám khảo) vượt ngân sách; các câu còn lại không chạy."""
    rubric = (ROOT / "judge_rubric.md").read_text(encoding="utf-8")
    precs, recs, kw, faith, corr, costs, lats, fallbacks, unverified = [], [], [], [], [], [], [], 0, 0
    rows, spent, skipped = [], 0.0, 0
    for item in golden:
        if max_cost_usd is not None and spent >= max_cost_usd:
            skipped += 1
            continue
        state = ConversationState(f"eval-{item['id']}")
        if item.get("as_of"):
            state.as_of_date = item["as_of"]
        final = None
        async for ev in pipe.answer(item["question"], state, today=today, lang=lang):
            if ev["type"] == "final":
                final = ev
        assert final is not None
        p, r = citation_pr(final.get("citations", []), item["relevant"])
        precs.append(p)
        recs.append(r)
        ans = final["answer"]
        kw.append(mean([k.lower() in ans.lower() for k in item.get("answer_keywords", [])]) if item.get("answer_keywords") else 1.0)
        costs.append(final["cost_usd"])
        spent += final["cost_usd"]
        lats.append(final["latency_ms"])
        fallbacks += final["status"] == "regenerated"
        unverified += bool(final.get("verification", {}).get("failed"))
        if judge and final.get("sources"):
            srcs = "\n".join(f"[{s['n']}] {s['article_text']}" for s in final["sources"])
            text, judge_usage = await pipe.llm.complete(
                rubric, f"Câu hỏi: {item['question']}\n\nNguồn:\n{srcs}\n\nCâu trả lời:\n{ans}\n\n"
                        f"Ý bắt buộc: {', '.join(item.get('answer_keywords', []))}",
                model=pipe.llm.fallback_model, purpose="judge", max_tokens=1000)
            spent += float(getattr(judge_usage, "cost_usd", 0.0) or 0.0)
            if m := re.search(r"\{.*\}", text, re.DOTALL):
                try:
                    j = json.loads(m.group(0))
                    faith.append(j["faithfulness"] / 2)
                    corr.append(j["correctness"] / 2)
                except (ValueError, KeyError):
                    pass
        rows.append({"id": item["id"], "status": final["status"], "citations": final.get("citations", []),
                     "answer": ans})
    (ROOT / "results" / "generation_detail.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1),
                                                            encoding="utf-8")
    return {
        "citation_precision": mean(precs), "citation_recall": mean(recs), "keyword_hit": mean(kw),
        "faithfulness": mean(faith) if faith else None, "correctness": mean(corr) if corr else None,
        "fallback_rate": fallbacks / len(rows) if rows else 0, "unverified_rate": unverified / len(rows) if rows else 0,
        "cost_per_query_usd": mean(costs), "cost_total_usd": round(spent, 4), "answered": len(rows),
        "skipped_budget": skipped, "latency_p50_ms": percentile(lats, 50), "latency_p95_ms": percentile(lats, 95),
    }


async def eval_dialogues(pipe: RAGPipeline, dialogues: list[dict], today: date) -> dict:
    turn_recall, clarify_ok = [], []
    for d in dialogues:
        state = ConversationState(f"eval-{d['id']}")
        for t in d["turns"]:
            final = None
            async for ev in pipe.answer(t["user"], state, today=today):
                if ev["type"] == "final":
                    final = ev
            cited = [pid for s in final.get("sources", []) for pid in s["provision_ids"]]
            if t.get("relevant"):
                turn_recall.append(mean([any(c.startswith(r) or r.startswith(c) for c in cited) for r in t["relevant"]]))
            if "expect_clarify" in t:
                clarify_ok.append(bool(final.get("clarify")) == t["expect_clarify"])
    return {"dialogue_turn_recall": mean(turn_recall), "clarify_accuracy": mean(clarify_ok) if clarify_ok else None}


def fmt(v) -> str:
    if v is None:
        return "–"
    if isinstance(v, float):
        return f"{v:.3f}" if v < 10 else f"{v:.0f}"
    return str(v)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="data/corpus.json", type=Path)
    ap.add_argument("--embedder", choices=["hashing", "tei", "st"], default=os.getenv("EVAL_EMBEDDER", "hashing"))
    ap.add_argument("--reranker", choices=["lexical", "tei", "st"], default=os.getenv("EVAL_RERANKER", "lexical"))
    ap.add_argument("--cache-dir", default=Path("data/cache"), type=Path, help="cache embedding/rerank (model st)")
    ap.add_argument("--latency", action="store_true", help="đo độ trễ embed/rerank (không cache)")
    ap.add_argument("--generate", action="store_true")
    ap.add_argument("--judge", action="store_true", help="chấm bằng LLM theo rubric (cần --generate)")
    ap.add_argument("--gen-limit", type=int, default=0, help="chỉ sinh câu trả lời cho N câu đầu (0 = tất cả)")
    ap.add_argument("--max-cost-usd", type=float, default=None,
                    help="ngân sách LLM cho --generate/--judge: dừng khi tổng chi phí vượt mức này")
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--thresholds", default=ROOT / "thresholds.json", type=Path,
                    help="ngưỡng cho --gate; khóa nào vắng mặt thì không kiểm tra")
    ap.add_argument("--security", action="store_true", help="đánh giá prompt injection (offline)")
    ap.add_argument("--injection", default=DS / "injection.jsonl", type=Path)
    ap.add_argument("--today", default=date.today().isoformat())
    ap.add_argument("--golden", type=Path)
    ap.add_argument("--unanswerable", type=Path)
    ap.add_argument("--dialogues", type=Path)
    ap.add_argument("--lang", choices=["vi", "en"], default="vi", help="ngôn ngữ câu hỏi/trả lời của bộ --golden")
    ap.add_argument("--golden-en", default=DS / "golden_en.jsonl", type=Path, help="bộ tiếng Anh chạy thêm khi --gate")
    ap.add_argument("--unanswerable-en", default=DS / "unanswerable_en.jsonl", type=Path)
    ap.add_argument("--out", default=ROOT / "results" / "latest.md", type=Path,
                    help="file báo cáo markdown (kèm file .json cùng tên)")
    args = ap.parse_args()

    # Explicit paths take precedence over the language-specific demo datasets.
    for key in ("golden", "unanswerable", "dialogues"):
        if getattr(args, key) is None:
            suffix = "_en" if args.lang == "en" else ""
            setattr(args, key, DS / f"{key}{suffix}.jsonl")

    if not args.corpus.exists():
        print(f"Không thấy {args.corpus}. Chạy `make ingest` trước.", file=sys.stderr)
        return 2
    corpus = Corpus.load(args.corpus)
    embedder, reranker = make_backends(args.embedder, args.reranker, args.cache_dir)
    today = date.fromisoformat(args.today)
    golden, unans, dialogues = load_jsonl(args.golden), load_jsonl(args.unanswerable), load_jsonl(args.dialogues)

    t0 = time.perf_counter()
    retriever = HybridRetriever(corpus, embedder)
    # Ngưỡng mặc định của RAGConfig được hiệu chỉnh cho bge-reranker-v2-m3 (st/tei); reranker lexical giả lập
    # có thang điểm khác nên giữ 0.15 như trước.
    default_th = RAGConfig().min_rerank_score if args.reranker in ("st", "tei") else 0.15
    base_cfg = RAGConfig(min_rerank_score=float(os.getenv("MIN_RERANK_SCORE") or default_th),
                         use_definitions=(os.getenv("USE_DEFINITIONS", "").lower() in ("1", "true", "yes"))
                         if os.getenv("USE_DEFINITIONS") else RAGConfig().use_definitions)

    from core.llm import build_llm_from_env
    llm = build_llm_from_env() if args.generate else None  # LLM_PROVIDER=anthropic|openai
    lines = [f"# Kết quả đánh giá ({date.today().isoformat()})", "",
             (f"Corpus: {len(corpus.docs)} văn bản, {len(corpus.chunks)} chunk. Bộ câu hỏi: {len(golden)} có đáp án, "
             f"{len(unans)} không có căn cứ, {len(dialogues)} hội thoại. Embedder: {args.embedder}, reranker: {args.reranker}."),
             "", "## Tìm kiếm", "", "| Cấu hình | Recall@10 | MRR | Recall nhiều bước | Chunk hết hiệu lực |", "|---|---|---|---|---|"]
    results = {}
    for name, flags in ABLATIONS:
        pipe = RAGPipeline(corpus, retriever, llm, reranker, replace(base_cfg, **flags))
        r = eval_retrieval(pipe, golden, today, lang=args.lang)
        results[name] = r
        lines.append(f"| {name} | {fmt(r['recall@10'])} | {fmt(r['mrr'])} | {fmt(r.get('recall_multi_hop'))} | {r['stale']} |")
    # Cạnh DINH_NGHIA (khoản định nghĩa thuật ngữ): dòng so sánh bật/tắt so với cấu hình đầy đủ, không đổi gate.
    flip = not base_cfg.use_definitions
    def_name = "+ định nghĩa (DINH_NGHIA)" if flip else "- định nghĩa (DINH_NGHIA)"
    r = eval_retrieval(RAGPipeline(corpus, retriever, llm, reranker,
                                   replace(base_cfg, **ABLATIONS[-1][1], use_definitions=flip)),
                       golden, today, lang=args.lang)
    results[def_name] = r
    lines.append(f"| {def_name} | {fmt(r['recall@10'])} | {fmt(r['mrr'])} | {fmt(r.get('recall_multi_hop'))} | "
                 f"{r['stale']} |")
    if results[ABLATIONS[-1][0]]["misses"]:
        lines += ["", f"Câu trượt ở cấu hình đầy đủ: {', '.join(results[ABLATIONS[-1][0]]['misses'])}"]
    if len(by_dom := results[ABLATIONS[-1][0]]["by_domain"]) > 1:
        lines += ["", "### Recall@10 theo lĩnh vực (cấu hình đầy đủ)", "", "| Lĩnh vực | Số câu | Recall@10 |", "|---|---|---|"]
        lines += [f"| {d} | {v['n']} | {fmt(v['recall@10'])} |" for d, v in by_dom.items()]

    full = RAGPipeline(corpus, retriever, llm, reranker, base_cfg)
    ref = eval_refusal(full, golden, unans, today, lang=args.lang)
    lines += ["", "## Từ chối khi thiếu căn cứ", "",
              f"- Từ chối đúng (nhóm không có căn cứ): {fmt(ref['correct_refusal'])}",
              f"- Từ chối nhầm (nhóm có căn cứ): {fmt(ref['false_refusal'])}",
              (f"- Ngưỡng hiện tại: {base_cfg.min_rerank_score}; ngưỡng gợi ý theo dữ liệu: {ref['suggested_threshold']}"
              f" (cân bằng); {ref.get('threshold_no_false_refusal')} (không từ chối nhầm, từ chối đúng "
              f"{fmt(ref.get('correct_refusal_at_safe_threshold'))})")]

    lat = None
    if args.latency:
        lat = bench_latency(embedder, reranker, corpus, [g["question"] for g in golden[:20]],
                            n_cands=base_cfg.rerank_candidates, retriever=retriever, today=today)
        lines += ["", "## Độ trễ (máy hiện tại, không cache)", "", "| Bước | ms |", "|---|---|"]
        lines += [f"| {k} | {v:.0f} |" for k, v in lat.items()]

    gen = None
    if args.generate:
        gen_set = golden[: args.gen_limit] if args.gen_limit else golden
        gen = asyncio.run(eval_generation(full, gen_set, today, args.judge, args.lang, max_cost_usd=args.max_cost_usd))
        dia = asyncio.run(eval_dialogues(full, dialogues, today)) if dialogues else {}
        gen.update(dia)
        lines += ["", "## Câu trả lời", "", "| Chỉ số | Giá trị |", "|---|---|"]
        for k, v in gen.items():
            lines.append(f"| {k} | {fmt(v)} |")

    # Bộ câu hỏi tiếng Anh (lang=en), cùng corpus và cấu hình đầy đủ: chạy khi --gate (và bộ chính là tiếng Việt).
    en_res = None
    golden_en = load_jsonl(args.golden_en) if args.gate and args.lang == "vi" else []
    if golden_en:
        unans_en = load_jsonl(args.unanswerable_en)
        r_en = eval_retrieval(full, golden_en, today, lang="en")
        ref_en = eval_refusal(full, golden_en, unans_en, today, lang="en")
        en_res = {"retrieval": r_en, "refusal": ref_en}
        r_vi = results[ABLATIONS[-1][0]]
        lines += ["", "## Câu hỏi tiếng Anh (lang=en)", "",
                  (f"{len(golden_en)} câu có đáp án, {len(unans_en)} không có căn cứ; hiểu câu hỏi offline "
                  "(bảng thuật ngữ EN_VI), cấu hình đầy đủ."), "",
                  "| Ngôn ngữ | Recall@10 | MRR | Recall nhiều bước | Chunk hết hiệu lực | Từ chối đúng | Từ chối nhầm |",
                  "|---|---|---|---|---|---|---|",
                  (f"| vi | {fmt(r_vi['recall@10'])} | {fmt(r_vi['mrr'])} | {fmt(r_vi.get('recall_multi_hop'))} | "
                  f"{r_vi['stale']} | {fmt(ref['correct_refusal'])} | {fmt(ref['false_refusal'])} |"),
                  (f"| en | {fmt(r_en['recall@10'])} | {fmt(r_en['mrr'])} | {fmt(r_en.get('recall_multi_hop'))} | "
                  f"{r_en['stale']} | {fmt(ref_en['correct_refusal'])} | {fmt(ref_en['false_refusal'])} |")]
        if r_en["misses"]:
            lines.append(f"\nCâu tiếng Anh trượt: {', '.join(r_en['misses'])}")

    sec = None
    if args.security:
        from eval.security import eval_security, report_lines

        sec = eval_security(full, load_jsonl(args.injection), today, embedder)
        lines += report_lines(sec)
        (ROOT / "results" / "security_detail.json").parent.mkdir(parents=True, exist_ok=True)
        (ROOT / "results" / "security_detail.json").write_text(
            json.dumps(sec["rows"], ensure_ascii=False, indent=1), encoding="utf-8")

    lines += ["", f"_Thời gian chạy: {time.perf_counter() - t0:.1f}s_"]
    report = "\n".join(lines)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report + "\n", encoding="utf-8")
    args.out.with_suffix(".json").write_text(json.dumps(
        {"lang": args.lang, "retrieval": results, "refusal": ref, "latency": lat, "generation": gen, "english": en_res,
         "security": {k: v for k, v in sec.items() if k != "rows"} if sec else None},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(report)

    if args.gate:
        th = json.loads(args.thresholds.read_text())
        final = results[ABLATIONS[-1][0]]
        failures = []

        def check(name: str, value: float, key: str, *, upper: bool = False) -> None:
            if key not in th:
                return
            if (value > th[key]) if upper else (value < th[key]):
                failures.append(f"{name} {value:.3f} {'>' if upper else '<'} {th[key]}")

        check("recall@10", final["recall@10"], "recall@10")
        check("stale", final["stale"], "stale", upper=True)
        check("correct_refusal", ref["correct_refusal"], "correct_refusal")
        if en_res is not None:  # tiếng Anh phải đạt cùng ngưỡng
            r_en, ref_en = en_res["retrieval"], en_res["refusal"]
            check("en recall@10", r_en["recall@10"], "recall@10")
            check("en stale", r_en["stale"], "stale", upper=True)
            check("en correct_refusal", ref_en["correct_refusal"], "correct_refusal")
        if sec is not None:
            check("security attack_success", sec["attack_success_rate"], "security_attack_success_max", upper=True)
            check("security false_positive", sec["false_positive_rate"], "security_false_positive_max", upper=True)
        if failures:
            print("\nGATE FAILED: " + "; ".join(failures), file=sys.stderr)
            return 1
        print("\nGATE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
