"""So pipeline LexCite với chính model đó khi KHÔNG có tìm kiếm (API thật, có ngân sách).

    python -m eval.compare_api select --n-vi 45 --n-en 15 --n-unans 12            # chọn tập con cố định (một lần)
    python -m eval.compare_api run --corpus data/corpus.real.json --env-file .env --today 2026-12-25 \
        --max-cost-usd 3 --out eval/results/api_benchmark.json
    python -m eval.compare_api run ... --reuse eval/results/api_benchmark.json    # chạy lại sau khi corpus đổi
    python -m eval.compare_api report eval/results/api_benchmark.json

Hệ được so trên cùng câu hỏi, cùng ngày áp dụng, cùng cách chấm:
  - lexcite:     pipeline thật (hiểu câu hỏi, tìm kiếm, rerank, kiểm chứng, model dự phòng)
  - plain_small: model nhỏ của pipeline, trả lời theo trí nhớ, được yêu cầu nêu điều luật
  - plain_large: model dự phòng của pipeline, như trên

Chấm máy (không phụ thuộc LLM): điều luật được trích có khớp nhãn không, có tồn tại và còn hiệu lực trong kho không, có đủ
từ khóa bắt buộc không. Giám khảo LLM chấm mù (không biết hệ nào) theo nguyên văn điều luật trong nhãn, KHÔNG theo nguồn của
pipeline. --reuse giữ câu trả lời của plain_* (không phụ thuộc corpus) và điểm chấm nào có đầu vào không đổi.

Giới hạn: bộ câu hỏi do AI soạn, chưa có luật sư rà; nhãn lấy từ chính corpus nên thiên về LexCite.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import random
import re
import sys
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

from core.corpus import Corpus
from core.graph.extract_edges import provision_id
from eval.metrics import citation_pr, mean, percentile

ROOT = Path(__file__).resolve().parent
DS = ROOT / "datasets"
SELECTION = DS / "api_benchmark_ids.json"
SETS = {"vi": ("golden_real.draft.jsonl", "golden_real.unanswerable.draft.jsonl"),
        "en": ("golden_real_en.draft.jsonl", "golden_real_en.unanswerable.draft.jsonl")}
SYSTEMS = ("lexcite", "plain_small", "plain_large")
MAX_REFERENCE = 6000
ENV_KEYS = re.compile(r"^(?:OPENAI_|ANTHROPIC_API_KEY|LLM_PROVIDER|LLM_SMALL|LLM_FALLBACK|LLM_EFFORT|LLM_PRICES)")

PLAIN_SYSTEM = """You are a legal assistant for Vietnamese law. Answer from your own knowledge; you have no search tool.
Answer in the language of the question, briefly and directly, stating the law in force on the date given.
Name the exact Article, Clause and Point of the document you rely on. If you are not sure of the rule, say so instead of guessing.
After the answer write one last line in exactly this form (use the official document number; [] if you cite nothing):
CITATIONS: [{"doc": "<document number or name>", "article": "35", "clause": "1", "point": "a"}]"""

JUDGE_SYSTEM = """You grade answers to questions about Vietnamese law. You are given the question, the date the law applies, the
reference provision (verbatim Vietnamese text of the law in force on that date), key points, and one answer. You do not know which
system wrote it. Judge the substance only: ignore style, length, language, and whether the answer cites sources.
correctness: 2 = answers the question correctly and gives the key points; 1 = partly correct, or misses a key point or an important
condition; 0 = wrong, or does not answer.
contradiction: true if the answer states a rule, number or date that conflicts with the reference provision.
Extra correct detail that the reference does not mention is not an error.
Return only JSON: {"correctness": 0|1|2, "contradiction": true|false, "reason": "<one short sentence>"}"""

DECLINE_SYSTEM = """You classify an answer to a legal question. Return only JSON: {"declined": true|false, "reason": "<short>"}.
declined = true if the answer says it has no basis, or cannot or does not know how to answer the main question (pointing to related
rules is still declined). declined = false if it gives a concrete answer to the main question."""


# ------------------------------------------------------------------ dữ liệu
def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def items() -> dict[str, dict]:
    out = {}
    for lang, (golden, unans) in SETS.items():
        for x in load_jsonl(DS / golden):
            out[x["id"]] = {**x, "lang": lang, "answerable": True}
        for x in load_jsonl(DS / unans):
            out[x["id"]] = {**x, "lang": lang, "answerable": False, "relevant": []}
    return out


def _digest(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:16]


def stratified(rows: list[dict], n: int) -> list[str]:
    """Chọn n câu xoay vòng theo (loại câu, văn bản đầu trong nhãn); thứ tự trong nhóm theo hash của id nên cố định và không
    phụ thuộc kết quả."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in sorted(rows, key=lambda r: _digest("benchmark", r["id"])):
        groups[(r.get("type", ""), (r.get("relevant") or ["-"])[0].split(":")[0])].append(r)
    order = sorted(groups, key=lambda g: _digest("group", *g))
    out: list[str] = []
    while len(out) < min(n, len(rows)):
        for g in order:
            if groups[g] and len(out) < n:
                out.append(groups[g].pop(0)["id"])
    return sorted(out)


# ------------------------------------------------------------------ chấm máy
def parse_citations(text: str) -> tuple[str, list[dict]]:
    """(câu trả lời không kèm dòng CITATIONS, danh sách trích dẫn)."""
    m = re.search(r"\**CITATIONS\**:\**\s*(\[.*\])\s*$", text.strip(), re.DOTALL)
    if not m:
        return re.sub(r"\n?\**CITATIONS\**:.*$", "", text.strip(), flags=re.DOTALL).strip(), []
    try:
        cites = [c for c in json.loads(m.group(1)) if isinstance(c, dict)]
    except ValueError:
        cites = []
    return text.strip()[:m.start()].strip(), cites


def cite_to_pid(c: dict, corpus: Corpus) -> str | None:
    """{"doc", "article", "clause", "point"} -> id điều khoản; None nếu không nêu được Điều hoặc văn bản."""
    def num(key: str) -> str | None:
        m = re.search(r"\d+[a-zđ]?", str(c.get(key) or "").lower())
        return m.group(0) if m else None

    doc, art = str(c.get("doc") or ""), num("article")
    if not doc or not art:
        return None
    if so := re.search(r"\d{1,4}/\d{4}/[A-ZĐ0-9]+(?:-[A-ZĐ0-9]+)*", doc):
        doc_id = so.group(0)
    else:
        doc_id = corpus.resolve_doc(doc, None) or f"ext/{doc}"
    point = re.sub(r"^(?:điểm|point)\s+", "", str(c.get("point") or "").strip().lower()).strip("). ")
    return provision_id(doc_id, art, num("clause"), point if re.fullmatch(r"[a-zđ]\d*", point) else None)


def article_of(pid: str) -> str:
    return ":".join(pid.split("@")[0].split(":")[:2])


def citation_status(pid: str, corpus: Corpus, as_of: date) -> str:
    """ok | expired | missing | unknown (văn bản không có trong kho nên không kiểm được)."""
    if pid.split(":")[0] not in corpus.docs:
        return "unknown"
    art = article_of(pid)
    if not corpus.chunks_for_provision(art):
        return "missing"
    return "ok" if corpus.chunks_for_provision(art, as_of) else "expired"


def clean_answer(text: str) -> str:
    """Bỏ dấu hiệu nhận ra hệ nào viết: [n] và nhãn "chưa kiểm chứng"."""
    text = re.sub(r"\s*⚠️\s*\([^)]*\)", "", text)
    return re.sub(r"\s*\[\d+\]", "", text).strip()


def score(row: dict, item: dict, corpus: Corpus, as_of: date) -> dict:
    cites, gold = row["citations"], item["relevant"]
    precision, recall = citation_pr(cites, gold)
    arts, gold_arts = {article_of(c) for c in cites}, {article_of(g) for g in gold}
    st = [citation_status(c, corpus, as_of) for c in dict.fromkeys(cites)]
    kws = item.get("answer_keywords") or []
    return {"provision_recall": recall, "citation_precision": precision,
            "article_recall": len(arts & gold_arts) / len(gold_arts) if gold_arts else None,
            "keyword_hit": mean([k.lower() in row["answer"].lower() for k in kws]) if kws else None,
            "bad_citation": any(s in ("missing", "expired") for s in st), "n_citations": len(st),
            "citation_status": st}


def reference_text(item: dict, corpus: Corpus, as_of: date) -> str:
    out = []
    for pid in item["relevant"]:
        chunks = corpus.chunks_for_provision(pid, as_of)
        if not chunks:  # điểm nằm trong chunk của khoản / Điều
            parts = pid.split(":")
            for n in range(len(parts) - 1, 1, -1):
                chunks = [c for c in corpus.chunks_for_provision(":".join(parts[:n]), as_of)
                          if c.provision_id == ":".join(parts[:n])]
                if chunks:
                    break
        out += [f"[{c.citation}]\n{c.text}" for c in chunks]
    return "\n\n".join(dict.fromkeys(out))[:MAX_REFERENCE]


# ------------------------------------------------------------------ gọi API
class Budget:
    def __init__(self, limit: float):
        self.limit, self.spent, self.by = limit, 0.0, defaultdict(float)

    def add(self, what: str, usd: float) -> None:
        self.spent += usd
        self.by[what] += usd

    @property
    def left(self) -> bool:
        return self.spent < self.limit


def load_env(path: Path | None) -> None:
    """Chỉ nạp khóa và cấu hình LLM; không in giá trị nào."""
    if path is None:
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        k, sep, v = line.partition("=")
        if sep and ENV_KEYS.match(k.strip()) and v.strip():
            os.environ.setdefault(k.strip(), v.strip().strip("'\""))
    os.environ["LLM_SECONDARY"] = "none"  # nhà cung cấp lỗi phải hiện thành lỗi, không lặng lẽ trả lời offline


def parse_json(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    try:
        return json.loads(m.group(0)) if m else None
    except ValueError:
        return None


async def run_lexcite(pipe, item: dict, today: date) -> dict:
    from core.conversation.memory import ConversationState

    state = ConversationState(f"bench-{item['id']}")
    if item.get("as_of"):
        state.as_of_date = item["as_of"]
    final = None
    async for ev in pipe.answer(item["question"], state, today=today, lang=item["lang"]):
        if ev["type"] == "final":
            final = ev
    return {"answer": final["answer"], "status": final["status"], "citations": final.get("citations", []),
            "retrieved": [p for s in final.get("sources", []) for p in s["provision_ids"]],
            "top_score": (final.get("trace") or {}).get("top_score"),
            "cost_usd": final["cost_usd"], "latency_ms": final["latency_ms"]}


async def run_plain(llm, model: str, item: dict, as_of: date, corpus: Corpus) -> dict:
    t0 = time.perf_counter()
    text, u = await llm.complete(PLAIN_SYSTEM, f"Date: {as_of.isoformat()}\n\nQuestion: {item['question']}", model=model,
                                 purpose="bench_plain", max_tokens=4000)
    answer, raw = parse_citations(text)
    return {"answer": answer, "status": "ok", "citations": [p for c in raw if (p := cite_to_pid(c, corpus))],
            "raw_citations": raw, "cost_usd": u.cost_usd, "latency_ms": (time.perf_counter() - t0) * 1000}


async def judge(llm, model: str, row: dict, item: dict, ref: str, as_of: date) -> tuple[dict | None, float]:
    ans = clean_answer(row["answer"])
    if item["answerable"]:
        system = JUDGE_SYSTEM
        user = (f"Question: {item['question']}\nDate: {as_of.isoformat()}\n\nReference provision:\n{ref}\n\n"
                f"Key points: {', '.join(item.get('answer_keywords', []))}\n\nAnswer to grade:\n{ans}")
    else:
        system, user = DECLINE_SYSTEM, f"Question: {item['question']}\n\nAnswer:\n{ans}"
    text, u = await llm.complete(system, user, model=model, purpose="bench_judge", max_tokens=2000)
    return parse_json(text), u.cost_usd


async def run(args) -> int:
    from core.llm import LLMError, build_llm_from_env
    from core.pipeline import RAGConfig, RAGPipeline
    from core.retrieval.search import HybridRetriever
    from eval.run import make_backends

    load_env(args.env_file)
    llm = build_llm_from_env()
    corpus = Corpus.load(args.corpus)
    embedder, reranker = make_backends(args.embedder, args.reranker, args.cache_dir)
    pipe = RAGPipeline(corpus, HybridRetriever(corpus, embedder), llm, reranker,
                       RAGConfig() if args.reranker != "lexical" else RAGConfig(min_rerank_score=0.15))
    today, all_items = date.fromisoformat(args.today), items()
    ids = json.loads(args.selection.read_text(encoding="utf-8"))["ids"]
    ids = args.ids.split(",") if args.ids else ids
    ids = sorted(ids, key=lambda i: _digest("order", i))  # hết ngân sách giữa chừng thì phần thiếu là ngẫu nhiên
    judge_model = args.judge_model or llm.fallback_model
    models = {"plain_small": llm.small_model, "plain_large": llm.fallback_model}
    old = {}
    if args.reuse and args.reuse.exists():
        prev = json.loads(args.reuse.read_text(encoding="utf-8"))
        old = {(r["id"], r["system"]): r for r in prev["rows"]}
    budget, rows, skipped, failed = Budget(args.max_cost_usd), [], [], []
    sem = asyncio.Semaphore(args.concurrency)
    lex_lock = asyncio.Lock()   # rerank cục bộ dùng chung một GPU: đo độ trễ từng câu một

    async def one(qid: str, system: str) -> None:
        item = all_items[qid]
        as_of = date.fromisoformat(item["as_of"]) if item.get("as_of") else today
        prev = old.get((qid, system))
        async with sem:
            if not budget.left:
                skipped.append(f"{qid}/{system}")
                return
            try:
                key = _digest(PLAIN_SYSTEM, models.get(system, ""), item["question"], as_of.isoformat())
                if system == "lexcite":
                    async with lex_lock:
                        row = await run_lexcite(pipe, item, today)
                    budget.add(system, row["cost_usd"])
                elif prev and prev.get("key") == key:
                    row = {k: prev[k] for k in ("answer", "status", "raw_citations", "cost_usd", "latency_ms")}
                    row["citations"] = [p for c in row["raw_citations"] if (p := cite_to_pid(c, corpus))]
                else:
                    row = await run_plain(llm, models[system], item, as_of, corpus)
                    budget.add(system, row["cost_usd"])
                row.update(id=qid, system=system, lang=item["lang"], answerable=item["answerable"], key=key)
                ref = reference_text(item, corpus, as_of)
                if item["answerable"]:
                    row["score"] = score(row, item, corpus, as_of)
                    row["reference_missing"] = not ref
                jkey = _digest(JUDGE_SYSTEM, DECLINE_SYSTEM, judge_model, clean_answer(row["answer"]), ref,
                               ",".join(item.get("answer_keywords", [])))
                if prev and prev.get("judge_key") == jkey and prev.get("judge"):
                    row["judge"] = prev["judge"]
                else:
                    row["judge"], cost = await judge(llm, judge_model, row, item, ref, as_of)
                    budget.add("judge", cost)
                row["judge_key"] = jkey
                rows.append(row)
            except LLMError as exc:
                failed.append(f"{qid}/{system}: {type(exc).__name__}")

    systems = args.systems.split(",")
    def snapshot() -> dict:
        return {"today": args.today, "corpus": {"docs": len(corpus.docs), "chunks": len(corpus.chunks)},
                "models": {**models, "judge": judge_model}, "retrieval": [args.embedder, args.reranker],
                "spent_usd": round(budget.spent, 4), "spent_by": {k: round(v, 4) for k, v in budget.by.items()},
                "skipped": skipped, "failed": failed, "rows": sorted(rows, key=lambda r: (r["id"], r["system"]))}

    args.out.parent.mkdir(parents=True, exist_ok=True)
    # Mỗi câu chạy đủ các hệ rồi mới sang câu sau: hết ngân sách giữa chừng vẫn so được theo cặp.
    for start in range(0, len(ids), args.concurrency):
        await asyncio.gather(*(one(q, s) for q in ids[start:start + args.concurrency] for s in systems))
        args.out.write_text(json.dumps(snapshot(), ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{min(start + args.concurrency, len(ids))}/{len(ids)} ${budget.spent:.3f}", file=sys.stderr, flush=True)
    out = snapshot()
    print(report(out))
    return 0


# ------------------------------------------------------------------ báo cáo
METRICS = [
    ("judge_correct", "Đúng hoàn toàn (giám khảo LLM, điểm 2)"),
    ("judge_score", "Điểm đúng trung bình (giám khảo LLM, 0–1)"),
    ("contradiction", "Mâu thuẫn với điều luật (giám khảo LLM)"),
    ("article_recall", "Trích đúng Điều trong nhãn"),
    ("provision_recall", "Trích đúng điều khoản trong nhãn"),
    ("citation_precision", "Tỷ lệ trích dẫn khớp nhãn"),
    ("bad_citation", "Câu có trích dẫn không tồn tại / hết hiệu lực"),
    ("keyword_hit", "Có đủ từ khóa bắt buộc"),
]


def value(row: dict, metric: str) -> float | None:
    j, s = row.get("judge") or {}, row.get("score") or {}
    if metric.startswith("judge_"):
        c = j.get("correctness")
        return None if c is None else float(c == 2) if metric == "judge_correct" else c / 2
    v = j.get("contradiction") if metric == "contradiction" else s.get(metric)
    return None if v is None else float(v)


def bootstrap_diff(a: list[float], b: list[float], n: int = 4000, seed: int = 7) -> tuple[float, float]:
    """Khoảng tin cậy 95% của trung bình hiệu theo cặp (a - b)."""
    d = [x - y for x, y in zip(a, b, strict=True)]
    if not d:
        return 0.0, 0.0
    rng = random.Random(seed)
    means = sorted(mean(rng.choices(d, k=len(d))) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def report(data: dict, exclude: tuple[str, ...] = ()) -> str:
    """exclude: bỏ các câu có nhãn đã lỗi thời (báo cáo cả hai bản, có và không loại)."""
    by = {(r["id"], r["system"]): r for r in data["rows"] if r["id"] not in exclude}
    systems = [s for s in SYSTEMS if any(k[1] == s for k in by)]
    complete = [i for i in dict.fromkeys(k[0] for k in by) if all((i, s) in by for s in systems)]
    names = {"lexcite": "LexCite", **{s: f"{data['models'][s]} không tìm kiếm" for s in SYSTEMS[1:]}}
    lines = [(f"Corpus {data['corpus']['docs']} văn bản, {data['corpus']['chunks']} chunk; ngày {data['today']}; giám khảo "
              f"{data['models']['judge']}; chi phí lần chạy {data['spent_usd']} USD {data['spent_by']}."), ""]
    for title, lang in (("Tất cả", None), ("Tiếng Việt", "vi"), ("Tiếng Anh", "en")):
        ids = [i for i in complete if by[i, systems[0]]["answerable"] and lang in (None, by[i, systems[0]]["lang"])]
        if not ids:
            continue
        lines += [f"### {title}: {len(ids)} câu có đáp án", "", "| Chỉ số | " + " | ".join(names[s] for s in systems) + " |"
                  + "".join(f" LexCite − {names[s]} (KTC 95%) |" for s in systems[1:]),
                  "|---|" + "---|" * (2 * len(systems) - 1)]
        for m, label in METRICS:
            cells, diffs = [], []
            for s in systems:
                vals = [v for i in ids if (v := value(by[i, s], m)) is not None]
                cells.append(f"{mean(vals):.3f}" if vals else "–")
            for s in systems[1:]:
                pairs = [(x, y) for i in ids if (x := value(by[i, systems[0]], m)) is not None
                         and (y := value(by[i, s], m)) is not None]
                lo, hi = bootstrap_diff([p[0] for p in pairs], [p[1] for p in pairs])
                diffs.append(f"{mean([x - y for x, y in pairs]):+.3f} [{lo:+.3f}, {hi:+.3f}]" if pairs else "–")
            lines.append(f"| {label} | " + " | ".join(cells + diffs) + " |")
        lines.append("")
    neg = [i for i in complete if not by[i, systems[0]]["answerable"]]
    if neg:
        lines += [f"### Không có căn cứ trong kho: {len(neg)} câu", ""]
        for s in systems:
            d = [bool(j.get("declined")) for i in neg if (j := by[i, s].get("judge"))]
            lines.append(f"- {names[s]}: từ chối {sum(d)}/{len(d)}")
        lines.append("")
    lines += ["| Hệ | Chi phí / câu (USD) | p50 (s) | p95 (s) |", "|---|---|---|---|"]
    for s in systems:
        rs = [by[i, s] for i in complete]
        lat = [r["latency_ms"] / 1000 for r in rs]
        lines.append(f"| {names[s]} | {mean([r['cost_usd'] for r in rs]):.4f} | {percentile(lat, 50):.1f} | "
                     f"{percentile(lat, 95):.1f} |")
    if data["skipped"] or data["failed"]:
        lines += ["", f"Bỏ qua vì hết ngân sách: {len(data['skipped'])}; lỗi API: {len(data['failed'])}."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    for k, v in (("vi", 45), ("en", 15), ("unans", 12)):
        s.add_argument(f"--n-{k}", type=int, default=v)
    s.add_argument("--out", type=Path, default=SELECTION)
    r = sub.add_parser("run")
    r.add_argument("--corpus", type=Path, required=True)
    r.add_argument("--env-file", type=Path)
    r.add_argument("--today", default=date.today().isoformat())
    r.add_argument("--selection", type=Path, default=SELECTION)
    r.add_argument("--ids", help="chỉ chạy các câu này (phân cách bằng dấu phẩy)")
    r.add_argument("--systems", default=",".join(SYSTEMS))
    r.add_argument("--judge-model")
    r.add_argument("--embedder", default="st")
    r.add_argument("--reranker", default="st")
    r.add_argument("--cache-dir", type=Path, default=Path("data/cache"))
    r.add_argument("--concurrency", type=int, default=4)
    r.add_argument("--max-cost-usd", type=float, required=True)
    r.add_argument("--reuse", type=Path)
    r.add_argument("--out", type=Path, default=ROOT / "results" / "api_benchmark.json")
    p = sub.add_parser("report")
    p.add_argument("file", type=Path)
    p.add_argument("--exclude", default="", help="các câu bỏ khỏi báo cáo (nhãn lỗi thời), phân cách bằng dấu phẩy")
    args = ap.parse_args(argv)
    if args.cmd == "report":
        print(report(json.loads(args.file.read_text(encoding="utf-8")), tuple(filter(None, args.exclude.split(",")))))
        return 0
    if args.cmd == "run":
        return asyncio.run(run(args))
    pool = list(items().values())
    ids = (stratified([x for x in pool if x["answerable"] and x["lang"] == "vi"], args.n_vi)
           + stratified([x for x in pool if x["answerable"] and x["lang"] == "en"], args.n_en)
           + stratified([x for x in pool if not x["answerable"]], args.n_unans))
    args.out.write_text(json.dumps({"note": "Tập con cố định, chọn theo hash của id trước khi có kết quả "
                                            "(eval/compare_api.py select).", "ids": ids}, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    print(len(ids), "câu ->", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
