"""Luồng trả lời một câu hỏi (8 bước). Lõi RAG không biết gì về gói, hạn mức hay thanh toán.

1. Hiểu câu hỏi (LLM nhỏ, JSON)          5. Rerank (cross-encoder)
2. Tra đích danh theo id                  6. Kiểm tra đủ căn cứ
3. Hybrid BM25 + vector -> RRF            7. Sinh câu trả lời (LLM nhỏ, stream)
4. Mở rộng một bước bằng graph            8. Kiểm chứng trích dẫn (+ sinh lại bằng model lớn nếu cần)
"""
from __future__ import annotations

import inspect
import logging
import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import date

from core.cache import SemanticCache
from core.conversation.memory import ConversationState
from core.conversation.rewrite import understand
from core.conversation.suggest import SUGGEST_MARKER, filter_answerable, split_answer_and_suggestions
from core.corpus import Corpus
from core.generation.prompts import (
    DISCLAIMER,
    GREETING_MESSAGE,
    LLM_UNAVAILABLE_MESSAGE,
    NO_BASIS_MESSAGE,
    OUT_OF_SCOPE_MESSAGE,
    REFUSED_MESSAGE,
    SYSTEM_ANSWER,
    SYSTEM_SUMMARIZE,
    format_sources,
)
from core.generation.verify_citations import VerificationResult, mark_unverified, verify
from core.graph.expand import expand_one_hop, order_by_hierarchy
from core.graph.validity import validity_label
from core.llm import LLM, LLMError, LLMRefused, QueryUnderstanding, StreamResult, UsageRecord
from core.models import ScoredChunk
from core.retrieval.lookup import find_direct_refs
from core.retrieval.rerank import Reranker, rerank, short_text, strip_time
from core.retrieval.search import HybridRetriever, SearchFilters

log = logging.getLogger(__name__)


@dataclass
class RAGConfig:
    k_each: int = 30
    rerank_candidates: int = 30         # 30 ≈ 50 về chất lượng trên corpus thật, rerank nhanh hơn ~40%
    top_k: int = 8
    max_articles: int = 6               # số Điều tối đa đưa vào model
    # dưới ngưỡng -> "chưa tìm thấy căn cứ". 0.5 hiệu chỉnh cho bge-reranker-v2-m3 trên corpus thật
    # (eval/thresholds_real.json, eval/results/real_models.md). Reranker lexical giả lập dùng thang khác (0.15).
    min_rerank_score: float = 0.5
    support_threshold: float = 0.2      # ngưỡng hỗ trợ câu-nguồn ở bước kiểm chứng
    max_fail_ratio: float = 0.3         # quá tỷ lệ này -> sinh lại bằng model dự phòng
    graph_max_extra: int = 4
    use_bm25: bool = True
    use_dense: bool = True
    use_rerank: bool = True
    use_graph: bool = True
    use_lookup: bool = True
    suggest_threshold: float = 0.15
    rerank_strip_time: bool = True      # bỏ "năm 2024", "hiện nay"... khỏi câu hỏi trước khi rerank
    rerank_short_text: bool = False     # rerank trên tên văn bản + tiêu đề Điều + nội dung (bỏ Chương/Mục)


@dataclass
class PrivateIndex:
    """Corpus riêng của một tổ chức (tài liệu người dùng tải lên) và chỉ mục của nó."""
    corpus: Corpus
    retriever: HybridRetriever


@dataclass
class RetrievalTrace:
    direct: list[str] = field(default_factory=list)
    candidates: int = 0
    after_graph: int = 0
    top_score: float = 0.0
    timings_ms: dict[str, float] = field(default_factory=dict)


@dataclass
class Source:
    n: int
    dieu_id: str
    doc_id: str
    citation: str
    doc_title: str
    validity: str
    url: str
    highlights: list[str]
    provision_ids: list[str]
    article_text: str
    score: float
    ocr: bool = False

    def public(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if k != "article_text"} | {"article_text": self.article_text}


class RAGPipeline:
    def __init__(self, corpus: Corpus, retriever: HybridRetriever, llm: LLM, reranker: Reranker | None,
                 config: RAGConfig | None = None, cache: SemanticCache | None = None):
        self.corpus, self.retriever, self.llm, self.reranker = corpus, retriever, llm, reranker
        self.cfg = config or RAGConfig()
        self.cache = cache

    # ------------------------------------------------------------------ bước 2-5
    async def _search(self, retriever, queries: list[str], filters: SearchFilters) -> list[ScoredChunk]:
        cfg = self.cfg
        res = retriever.search(queries, filters, k_each=cfg.k_each, use_bm25=cfg.use_bm25,
                               use_dense=cfg.use_dense, limit=cfg.rerank_candidates)
        return list(await res) if inspect.isawaitable(res) else list(res)

    def _owner(self, chunk, private: PrivateIndex | None) -> Corpus:
        if private is not None and chunk.doc_id in private.corpus.docs:
            return private.corpus
        return self.corpus

    async def retrieve(self, queries: list[str], as_of: date, *, legal_field: str = "", question_for_lookup: str = "",
                       boost_provisions: list[str] | None = None, private: PrivateIndex | None = None,
                       ) -> tuple[list[ScoredChunk], RetrievalTrace]:
        cfg, trace = self.cfg, RetrievalTrace()
        t0 = time.perf_counter()
        direct: list[ScoredChunk] = []
        if cfg.use_lookup and question_for_lookup:
            for ref in find_direct_refs(question_for_lookup, self.corpus):
                for c in self.corpus.chunks_for_provision(ref.provision_id, as_of):
                    direct.append(ScoredChunk(c, 1.0, source="lookup"))
                trace.direct.append(ref.provision_id)
        trace.timings_ms["lookup"] = (time.perf_counter() - t0) * 1000

        t0 = time.perf_counter()
        filters = SearchFilters(as_of=as_of, legal_field=legal_field)
        cands = await self._search(self.retriever, queries, filters)
        if not cands and legal_field:  # lĩnh vực đoán sai -> bỏ lọc lĩnh vực
            cands = await self._search(self.retriever, queries, SearchFilters(as_of=as_of))
        if private is not None:  # tài liệu riêng của tổ chức (không bao giờ lẫn sang tổ chức khác)
            cands += await self._search(private.retriever, queries, SearchFilters(as_of=as_of))
        # Ưu tiên điều khoản đã trích ở lượt trước (câu hỏi nối tiếp).
        if boost_provisions:
            for pid in boost_provisions:
                for c in self.corpus.chunks_for_provision(pid, as_of):
                    cands.append(ScoredChunk(c, 0.0, source="context"))
        trace.timings_ms["hybrid"] = (time.perf_counter() - t0) * 1000
        trace.candidates = len(cands)

        t0 = time.perf_counter()
        if cfg.use_graph and cands:
            cands = expand_one_hop(self.corpus, cands[: cfg.top_k * 2], as_of, max_extra=cfg.graph_max_extra) + \
                cands[cfg.top_k * 2:]
        trace.after_graph = len(cands)
        trace.timings_ms["graph"] = (time.perf_counter() - t0) * 1000

        # gộp trùng
        seen, uniq = set(), []
        for sc in direct + cands:
            if sc.chunk.chunk_id not in seen:
                seen.add(sc.chunk.chunk_id)
                uniq.append(sc)

        t0 = time.perf_counter()
        rerank_query = queries[0] if queries else question_for_lookup
        if cfg.rerank_strip_time:
            rerank_query = strip_time(rerank_query)
        if cfg.use_rerank and self.reranker is not None and uniq:
            ranked = rerank(self.reranker, rerank_query, uniq[: cfg.rerank_candidates + len(direct)], top_k=cfg.top_k,
                            text_fn=short_text if cfg.rerank_short_text else None)
            # Kết quả tra đích danh luôn giữ, đặt lên đầu.
            direct_ids = {d.chunk.chunk_id for d in direct}
            ranked = [ScoredChunk(d.chunk, 1.0, "lookup") for d in direct] + \
                [r for r in ranked if r.chunk.chunk_id not in direct_ids]
            ranked = ranked[: max(cfg.top_k, len(direct))]
        else:
            ranked = uniq[: cfg.top_k]
        trace.timings_ms["rerank"] = (time.perf_counter() - t0) * 1000
        trace.top_score = ranked[0].score if ranked else 0.0
        return order_by_hierarchy(ranked) if ranked and ranked[0].source != "lookup" else ranked, trace

    def build_sources(self, hits: list[ScoredChunk], as_of: date, private: PrivateIndex | None = None) -> list[Source]:
        """Gom các khoản theo Điều (small-to-big): model thấy cả Điều, trích dẫn vẫn chỉ đúng khoản."""
        groups: dict[str, list[ScoredChunk]] = {}
        for h in hits:
            groups.setdefault(h.chunk.dieu_id, []).append(h)
        sources: list[Source] = []
        for dieu_id, items in list(groups.items())[: self.cfg.max_articles]:
            best = items[0].chunk
            owner = self._owner(best, private)
            doc = owner.docs.get(best.doc_id)
            note = ""
            if best.source_doc_id and best.source_doc_id != best.doc_id:
                note = f"\n(Nội dung đã được sửa đổi, bổ sung bởi văn bản số {best.source_doc_id})"
            sources.append(Source(
                n=len(sources) + 1, dieu_id=dieu_id, doc_id=best.doc_id,
                citation=best.citation if len(items) == 1 else _merge_citations([i.chunk.citation for i in items]),
                doc_title=doc.display_name if doc else best.doc_id,
                validity=validity_label(best, as_of), url=doc.source_url if doc else "",
                highlights=[i.chunk.text for i in items], provision_ids=[i.chunk.provision_id for i in items],
                article_text=owner.article_text(best, as_of) + note, score=max(i.score for i in items),
                ocr=any(i.chunk.ocr for i in items),
            ))
        return sources

    # ------------------------------------------------------------------ toàn luồng
    async def answer(self, question: str, state: ConversationState, *, today: date | None = None,
                     private: PrivateIndex | None = None, allow_fallback: bool = True) -> AsyncIterator[dict]:
        today = today or date.today()
        usage: list[UsageRecord] = []
        t_start = time.perf_counter()

        # 1. Hiểu câu hỏi
        fields = sorted({d.legal_field for d in self.corpus.docs.values() if d.legal_field})
        u, rec = await understand(self.llm, state, question, fields, today)
        if rec:
            usage.append(rec)
        state.merge_facts(u.user_facts)
        if u.as_of_date:
            state.as_of_date = u.as_of_date
        as_of = state.as_of() if state.as_of_date else today
        yield {"type": "understanding", "standalone_question": u.standalone_question, "intent": u.intent,
               "as_of_date": as_of.isoformat(), "user_facts": state.user_facts}
        state.add_user(question)

        if u.intent in ("greeting", "out_of_scope"):
            msg = GREETING_MESSAGE if u.intent == "greeting" else OUT_OF_SCOPE_MESSAGE
            state.add_assistant(msg, [])
            yield {"type": "final", "answer": msg, "sources": [], "suggestions": [], "status": u.intent,
                   **_usage_summary(usage, t_start)}
            return

        # Semantic cache
        # Không dùng cache khi có tài liệu riêng: câu trả lời có thể chứa nội dung riêng của tổ chức.
        if (self.cache is not None and private is None and not state.user_facts
                and (hit := self.cache.get(u.standalone_question, as_of.isoformat())) is not None):
            state.add_assistant(hit["answer"], hit.get("citations", []))
            # Giữ đúng thứ tự sự kiện như khi không cache (sources -> token -> final) để client mở bảng nguồn.
            yield {"type": "sources", "sources": hit.get("sources", [])}
            yield {"type": "token", "text": hit["answer"]}
            yield {**hit, "cached": True, **_usage_summary(usage, t_start)}
            return

        # 2-5. Tìm kiếm
        queries = list(dict.fromkeys([u.standalone_question, *u.search_queries]))
        boost = state.active_provisions if u.intent == "follow_up" else None
        hits, trace = await self.retrieve(queries, as_of, legal_field=u.legal_field,
                                          question_for_lookup=" ".join([question, *u.article_refs]),
                                          boost_provisions=boost, private=private)

        # 6. Đủ căn cứ?
        if not hits or (not trace.direct and self.cfg.use_rerank and self.reranker is not None
                        and trace.top_score < self.cfg.min_rerank_score):
            state.add_assistant(NO_BASIS_MESSAGE, [])
            yield {"type": "final", "answer": NO_BASIS_MESSAGE, "sources": [], "suggestions": [],
                   "status": "no_basis", "trace": trace.__dict__, **_usage_summary(usage, t_start)}
            return

        sources = self.build_sources(hits, as_of, private)
        yield {"type": "sources", "sources": [s.public() for s in sources]}  # hiện bảng nguồn trước khi model viết xong

        # 7. Sinh câu trả lời (stream)
        user_msg = self._answer_input(u, state, sources, as_of)
        result = StreamResult()
        buffer = ""
        emitted = 0
        hold = len(SUGGEST_MARKER)
        stop_emitting = False
        try:
            async for piece in self.llm.stream_answer(SYSTEM_ANSWER, user_msg, result):
                if stop_emitting:
                    continue
                buffer += piece
                if SUGGEST_MARKER in buffer:
                    cut = buffer.index(SUGGEST_MARKER)
                    if cut > emitted:
                        yield {"type": "token", "text": buffer[emitted:cut]}
                    stop_emitting = True
                    continue
                safe = len(buffer) - hold
                if safe > emitted:
                    yield {"type": "token", "text": buffer[emitted:safe]}
                    emitted = safe
        except LLMError as exc:  # từ chối / nhà cung cấp sự cố: kết thúc êm, không 500 giữa luồng
            refused = isinstance(exc, LLMRefused)
            log.warning("answer generation failed (%s): %s", type(exc).__name__, exc)
            if result.usage or getattr(exc, "usage", None):
                usage.append(result.usage or exc.usage)
            msg = REFUSED_MESSAGE if refused else LLM_UNAVAILABLE_MESSAGE
            if buffer:  # đã hiện một phần câu trả lời -> thay bằng thông báo
                yield {"type": "replace", "text": msg}
            state.add_assistant(msg, [])
            yield {"type": "final", "answer": msg, "disclaimer": DISCLAIMER,
                   "sources": [s.public() for s in sources], "cited": [], "citations": [], "suggestions": [],
                   "status": "refused" if refused else "llm_unavailable", "clarify": None,
                   "trace": trace.__dict__, **_usage_summary(usage, t_start)}
            return
        if not stop_emitting and len(buffer) > emitted:
            yield {"type": "token", "text": buffer[emitted:]}
        if result.usage:
            usage.append(result.usage)
        answer_text, suggestions = split_answer_and_suggestions(result.text)

        # 8. Kiểm chứng trích dẫn
        src_texts = [s.article_text for s in sources]
        ver = verify(answer_text, src_texts, self.reranker, support_threshold=self.cfg.support_threshold)
        status = "ok"
        if allow_fallback and ver.fail_ratio > self.cfg.max_fail_ratio:
            try:
                regen, rec = await self.llm.complete(SYSTEM_ANSWER, user_msg, model=self.llm.fallback_model,
                                                     purpose="answer_fallback", max_tokens=8000)
                usage.append(rec)
                answer2, sugg2 = split_answer_and_suggestions(regen)
                ver2 = verify(answer2, src_texts, self.reranker, support_threshold=self.cfg.support_threshold)
                if answer2.strip() and ver2.checked and ver2.fail_ratio <= ver.fail_ratio:
                    answer_text, suggestions, ver, status = answer2, sugg2 or suggestions, ver2, "regenerated"
                    yield {"type": "replace", "text": answer_text}
            except Exception as exc:  # noqa: BLE001
                log.warning("fallback generation failed: %s", exc)
        if ver.failed:
            answer_text = mark_unverified(answer_text, ver)
            status = status if status != "ok" else "partially_verified"

        suggestions = filter_answerable(suggestions, self._quick_score, self.cfg.suggest_threshold)
        cited = sorted(ver.cited_indices)
        citations = [pid for s in sources if s.n in cited for pid in s.provision_ids]
        state.add_assistant(answer_text, citations)

        final = {
            "type": "final", "answer": answer_text, "disclaimer": DISCLAIMER,
            "sources": [s.public() for s in sources], "cited": cited, "citations": citations,
            "suggestions": suggestions, "status": status,
            "clarify": ({"question": u.clarify_question, "options": u.clarify_options[:3]}
                        if u.missing_info and u.clarify_question else None),
            "verification": _ver_summary(ver), "trace": trace.__dict__,
        }
        if self.cache is not None and private is None and status == "ok" and not state.user_facts:
            self.cache.put(u.standalone_question, as_of.isoformat(), {s.doc_id for s in sources}, final)
        yield {**final, **_usage_summary(usage, t_start)}

        # Tóm tắt hội thoại cũ (sau khi đã trả lời xong, không làm chậm người dùng)
        if state.needs_summary():
            try:
                old = "\n".join(f"{t.role}: {t.content}" for t in state.pending_summary)
                summary, rec = await self.llm.complete(SYSTEM_SUMMARIZE, f"{state.summary}\n{old}", purpose="summary",
                                                       max_tokens=600)
                state.summary, state.pending_summary = summary.strip(), []
                usage.append(rec)
            except Exception as exc:  # noqa: BLE001
                log.warning("summary failed: %s", exc)

    def _answer_input(self, u: QueryUnderstanding, state: ConversationState, sources: list[Source], as_of: date) -> str:
        parts = [format_sources([(s.citation, s.validity, s.article_text) for s in sources])]
        parts.append(f"Ngày áp dụng: {as_of.strftime('%d/%m/%Y')}")
        if state.user_facts:
            parts.append("Dữ kiện người dùng đã cho: " + "; ".join(state.user_facts))
        if u.missing_info and u.clarify_question:
            parts.append(f"<hoi_lai>{u.clarify_question}</hoi_lai>")
        parts.append(f"Câu hỏi: {u.standalone_question}")
        return "\n\n".join(parts)

    def _quick_score(self, q: str) -> float:
        bm25 = getattr(self.retriever, "bm25", None)
        if bm25 is None:
            return 1.0
        res = bm25.search(q, 5, SearchFilters(as_of=date.today()))
        if not res:
            return 0.0
        if self.reranker is None:
            return 1.0
        return max(self.reranker.score(q, [r.chunk.embed_text for r in res]))


_RE_CIT = re.compile(r"^(?:Điểm (?P<diem>\S+) )?(?:Khoản (?P<khoan>\S+) )?Điều (?P<dieu>\S+) (?P<doc>.+)$")


def _merge_citations(cits: list[str]) -> str:
    """Gộp các khoản cùng Điều: 'Khoản 1, 2 Điều 35 Bộ luật Lao động số 45/2019/QH14'."""
    cits = list(dict.fromkeys(cits))
    parsed = [_RE_CIT.match(c) for c in cits]
    if not all(parsed) or len({(m["dieu"], m["doc"]) for m in parsed}) != 1:
        return "; ".join(cits)
    m0 = parsed[0]
    if any(m["diem"] for m in parsed) or any(not m["khoan"] for m in parsed):
        parts = [" ".join(x for x in (f"điểm {m['diem']}" if m["diem"] else "",
                                       f"khoản {m['khoan']}" if m["khoan"] else "") if x) or "toàn Điều"
                 for m in parsed]
        return f"Điều {m0['dieu']} {m0['doc']} ({'; '.join(parts)})"
    khoans = sorted({m["khoan"] for m in parsed}, key=lambda k: (len(k), k))
    return f"Khoản {', '.join(khoans)} Điều {m0['dieu']} {m0['doc']}"


def _ver_summary(v: VerificationResult) -> dict:
    return {"fail_ratio": round(v.fail_ratio, 3),
            "failed": [{"text": s.text, "reasons": s.reasons} for s in v.failed]}


def _usage_summary(usage: list[UsageRecord], t_start: float) -> dict:
    return {
        "usage": [u.__dict__ | {"cost_usd": round(u.cost_usd, 6)} for u in usage],
        "cost_usd": round(sum(u.cost_usd for u in usage), 6),
        "latency_ms": round((time.perf_counter() - t_start) * 1000, 1),
    }
