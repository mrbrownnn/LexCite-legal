"""Luồng trả lời một câu hỏi (8 bước). Lõi RAG không biết gì về gói, hạn mức hay thanh toán.

1. Hiểu câu hỏi (LLM nhỏ, JSON)          5. Rerank (cross-encoder)
2. Tra đích danh theo id                  6. Kiểm tra đủ căn cứ
3. Hybrid BM25 + vector -> RRF            7. Sinh câu trả lời (LLM nhỏ, stream)
4. Mở rộng một bước bằng graph            8. Kiểm chứng trích dẫn (+ sinh lại bằng model lớn nếu cần)

Ngôn ngữ trả lời `lang` ("vi" | "en"): kho văn bản luôn tiếng Việt. Câu hỏi tiếng Anh được tìm bằng truy vấn
tiếng Việt (do LLM sinh, hoặc bảng thuật ngữ khi offline); câu trả lời, thông báo, nhãn hiệu lực theo `lang`;
trích nguyên văn vẫn giữ tiếng Việt nên bước kiểm chứng không đổi.

An toàn (core.security, docs/security/prompt_injection.md): cổng câu hỏi (chặn -> "blocked_injection"), nguồn
được spotlight theo mã ranh giới ngẫu nhiên, system prompt có quy tắc an toàn + canary, đầu ra được lọc ảnh /
liên kết / HTML cả khi stream, kiểm tra lộ system prompt, bộ nhớ hội thoại được vệ sinh.
"""
from __future__ import annotations

import asyncio
import inspect
import logging
import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field, replace
from datetime import date
from typing import TYPE_CHECKING

from core import telemetry
from core.cache import PUBLIC_SCOPE, PgSemanticCache, SemanticCache
from core.conversation.memory import ConversationState
from core.conversation.rewrite import understand
from core.conversation.suggest import (
    MARKER_HOLD,
    filter_answerable,
    find_marker,
    split_answer_and_suggestions,
)
from core.corpus import Corpus
from core.generation.citations_en import bilingual_citation
from core.generation.prompts import (
    LANG_NAMES,
    NO_BASIS_SENTINEL,
    format_sources,
    is_no_basis,
    system_answer,
    system_summarize,
)
from core.generation.verify_citations import (
    VerificationResult,
    article_numbers,
    cited_in_order,
    mark_unverified,
    renumber_citations,
    verify,
)
from core.graph.expand import expand_definitions, expand_one_hop, order_by_hierarchy
from core.graph.validity import amount_adjustments, validity_code, validity_label
from core.i18n_messages import Lang, msg, norm_lang
from core.llm import LLM, LLMError, LLMRefused, QueryUnderstanding, StreamResult, UsageRecord
from core.models import ScoredChunk
from core.retrieval.lookup import find_direct_refs
from core.retrieval.rerank import Reranker, rerank, short_text, strip_time
from core.retrieval.search import HybridRetriever, SearchFilters
from core.retrieval.synonyms import translate_query
from core.security import (
    BLOCKED_STATUS,
    InputGuard,
    SafeStream,
    allowed_domains,
    canary,
    clean_facts,
    detect,
    detect_leak,
    escape_tags,
    harden_system,
    hardening_note,
    injected_snippets,
    new_boundary,
    sanitize_markdown,
    sanitize_memory,
    strip_injected_echo,
)
from core.telemetry import stage
from core.text.lang import detect_lang

if TYPE_CHECKING:
    from core.store.neo4j_graph import Neo4jGraph

log = logging.getLogger(__name__)


async def _maybe_await(v):
    return await v if inspect.isawaitable(v) else v


@dataclass
class RAGConfig:
    k_each: int = 30
    rerank_candidates: int = 30         # 30 ≈ 50 về chất lượng trên corpus thật, rerank nhanh hơn ~40%
    top_k: int = 8
    max_articles: int = 6               # số Điều tối đa đưa vào model
    # dưới ngưỡng -> "chưa tìm thấy căn cứ". 0.5 hiệu chỉnh cho bge-reranker-v2-m3 trên corpus thật 87 văn bản
    # (21/12/2026, eval/thresholds_real.json, eval/results/real_models.md). Reranker lexical giả lập dùng thang khác (0.15).
    min_rerank_score: float = 0.5
    support_threshold: float = 0.2      # ngưỡng hỗ trợ câu-nguồn ở bước kiểm chứng
    max_fail_ratio: float = 0.3         # quá tỷ lệ này -> sinh lại bằng model dự phòng
    graph_max_extra: int = 4
    # Cạnh DINH_NGHIA: câu hỏi nhắc thuật ngữ được định nghĩa trong văn bản của hit -> nối khoản định nghĩa
    # vào sau kết quả rerank (tối đa definitions_max_extra chunk, không trùng)
    use_definitions: bool = False
    definitions_max_extra: int = 2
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
    """Corpus riêng của một tổ chức (tài liệu người dùng tải lên) và chỉ mục của nó.

    cache_scope: phạm vi semantic cache riêng của tổ chức ("org:<org_id>:<phiên bản tài liệu>"); để trống thì
    không dùng cache khi có tài liệu riêng (câu trả lời có thể chứa nội dung riêng của tổ chức)."""
    corpus: Corpus
    retriever: HybridRetriever
    cache_scope: str = ""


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
    citation_en: str = ""        # "Article 35.1, Labour Code No. 45/2019/QH14 (Khoản 1 Điều 35 Bộ luật Lao động)"
    validity_code: str = ""      # valid | conditional | amended | valid_until | expired (không phụ thuộc ngôn ngữ)
    injection_score: float = 0.0  # điểm nghi chèn lệnh của nội dung nguồn (>= 0.4: được đánh dấu khi đưa vào model)
    valid_from: str = ""         # YYYY-MM-DD: ngày bắt đầu áp dụng nội dung này (bản sửa đổi: ngày văn bản sửa có hiệu lực)

    def public(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if k != "article_text"} | {"article_text": self.article_text}


class RAGPipeline:
    def __init__(self, corpus: Corpus, retriever: HybridRetriever, llm: LLM, reranker: Reranker | None,
                 config: RAGConfig | None = None, cache: SemanticCache | PgSemanticCache | None = None,
                 guard: InputGuard | None = None, graph: Neo4jGraph | None = None):
        self.graph = graph          # None: dùng cạnh trong corpus (kho từ file, test, eval)
        self.corpus, self.retriever, self.llm, self.reranker = corpus, retriever, llm, reranker
        self.cfg = config or RAGConfig()
        self.cache = cache
        self.guard = guard or InputGuard()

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
        with telemetry.collect_timings() as timings:
            ranked, trace = await self._retrieve(queries, as_of, legal_field=legal_field,
                                                 question_for_lookup=question_for_lookup,
                                                 boost_provisions=boost_provisions, private=private)
        trace.timings_ms.update({k: round(v, 2) for k, v in timings.items()})
        return ranked, trace

    async def _retrieve(self, queries: list[str], as_of: date, *, legal_field: str, question_for_lookup: str,
                        boost_provisions: list[str] | None, private: PrivateIndex | None,
                        ) -> tuple[list[ScoredChunk], RetrievalTrace]:
        cfg, trace = self.cfg, RetrievalTrace()
        direct: list[ScoredChunk] = []
        with stage("lookup") as sp:
            if cfg.use_lookup and question_for_lookup:
                for ref in find_direct_refs(question_for_lookup, self.corpus):
                    for c in self.corpus.chunks_for_provision(ref.provision_id, as_of):
                        direct.append(ScoredChunk(c, 1.0, source="lookup"))
                    trace.direct.append(ref.provision_id)
            sp.set_attribute("rag.lookup.direct_refs", len(trace.direct))

        with stage("hybrid", queries=len(queries), private_index=private is not None) as sp:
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
            trace.candidates = len(cands)
            sp.set_attribute("rag.candidates", len(cands))

        with stage("graph_expand") as sp:
            if cfg.use_graph and cands:
                head = cands[: cfg.top_k * 2]
                view = await self.graph.expansion(h.chunk.provision_id for h in head) if self.graph else None
                cands = expand_one_hop(self.corpus, head, as_of, max_extra=cfg.graph_max_extra, graph=view) + cands[cfg.top_k * 2:]
            trace.after_graph = len(cands)
            sp.set_attribute("rag.candidates_after_graph", len(cands))

        # gộp trùng
        seen, uniq = set(), []
        for sc in direct + cands:
            if sc.chunk.chunk_id not in seen:
                seen.add(sc.chunk.chunk_id)
                uniq.append(sc)

        with stage("rerank") as sp:
            rerank_query = queries[0] if queries else question_for_lookup
            if cfg.rerank_strip_time:
                rerank_query = strip_time(rerank_query)
            if cfg.use_rerank and self.reranker is not None and uniq:
                ranked = rerank(self.reranker, rerank_query, uniq[: cfg.rerank_candidates + len(direct)],
                                top_k=cfg.top_k, text_fn=short_text if cfg.rerank_short_text else None)
                # Kết quả tra đích danh luôn giữ, đặt lên đầu.
                direct_ids = {d.chunk.chunk_id for d in direct}
                ranked = [ScoredChunk(d.chunk, 1.0, "lookup") for d in direct] + \
                    [r for r in ranked if r.chunk.chunk_id not in direct_ids]
                ranked = ranked[: max(cfg.top_k, len(direct))]
            else:
                ranked = uniq[: cfg.top_k]
            trace.top_score = ranked[0].score if ranked else 0.0
            sp.set_attributes({"rag.rerank.input": min(len(uniq), cfg.rerank_candidates + len(direct)),
                               "rag.rerank.output": len(ranked), "rag.rerank.top_score": float(trace.top_score)})
        ranked = order_by_hierarchy(ranked) if ranked and ranked[0].source != "lookup" else ranked
        if cfg.use_definitions and ranked:
            # Sau rerank: khoản định nghĩa hiếm khi tự lọt top (cross-encoder chấm nó thấp vì không phải câu trả
            # lời), nên nối vào cuối làm ngữ cảnh, không đẩy hit nào ra khỏi danh sách.
            with stage("definitions") as sp:
                view = await self.graph.definitions(h.chunk.doc_id for h in ranked) if self.graph else None
                extra = expand_definitions(self.corpus, " ".join([*queries, question_for_lookup]), ranked, as_of,
                                           max_extra=cfg.definitions_max_extra, graph=view)
                floor = min(h.score for h in ranked)
                ranked += [ScoredChunk(e.chunk, floor, e.source) for e in extra]
                sp.set_attribute("rag.definitions", len(extra))
        return ranked, trace

    async def build_sources(self, hits: list[ScoredChunk], as_of: date, private: PrivateIndex | None = None,
                            lang: str = "vi") -> list[Source]:
        """Gom các khoản theo Điều (small-to-big): model thấy cả Điều, trích dẫn vẫn chỉ đúng khoản."""
        view = await self.graph.adjustments(h.chunk.provision_id for h in hits) if self.graph and hits else None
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
                note = "\n" + msg("amended_note", lang, doc=best.source_doc_id)
            # Mức tiền đã bị một văn bản sau điều chỉnh (Nghị quyết 954/2020 với mức 3,6 triệu của Luật Thuế TNCN):
            # câu chữ không đổi nên chunk vẫn "còn hiệu lực"; ghi rõ để model và người đọc không dùng mức cũ.
            for adj in amount_adjustments(owner, [i.chunk.provision_id for i in items], as_of, best.valid_from,
                                          graph=view if owner is self.corpus else None):
                when = f"{adj.valid_from:%d/%m/%Y}" if adj.valid_from else "?"
                note += "\n" + msg("adjusted_note", lang, citation=adj.citation, date=when)
            citation = best.citation if len(items) == 1 else _merge_citations([i.chunk.citation for i in items])
            article_text = owner.article_text(best, as_of) + note
            sources.append(Source(
                n=len(sources) + 1, dieu_id=dieu_id, doc_id=best.doc_id, citation=citation,
                doc_title=doc.display_name if doc else best.doc_id,
                validity=validity_label(best, as_of, lang), url=doc.source_url if doc else "",
                highlights=[i.chunk.text for i in items], provision_ids=[i.chunk.provision_id for i in items],
                article_text=article_text, score=max(i.score for i in items),
                ocr=any(i.chunk.ocr for i in items),
                citation_en=bilingual_citation(citation), validity_code=validity_code(best, as_of),
                injection_score=detect(article_text).score,
                valid_from=best.valid_from.isoformat() if best.valid_from else "",
            ))
        return sources

    @staticmethod
    def queries_for(u: QueryUnderstanding, question: str) -> list[str]:
        """Truy vấn tìm kiếm: câu hỏi độc lập + truy vấn của bước hiểu. Câu hỏi tiếng Anh: truy vấn tiếng Việt
        đứng trước (reranker chấm theo truy vấn đầu tiên), thêm bản dịch thuật ngữ nếu chưa có truy vấn tiếng Việt."""
        queries = [q for q in dict.fromkeys([u.standalone_question, *u.search_queries]) if q and q.strip()]
        if u.detected_lang == "en" or detect_lang(question) == "en":
            vi = [q for q in queries if detect_lang(q) == "vi"]
            if not vi and (t := translate_query(question)):
                vi = [t]
            queries = list(dict.fromkeys([*vi, *queries]))
        return queries or [question]

    # ------------------------------------------------------------------ toàn luồng
    async def answer(self, question: str, state: ConversationState, *, today: date | None = None,
                     private: PrivateIndex | None = None, allow_fallback: bool = True,
                     lang: Lang | None = None) -> AsyncIterator[dict]:
        """Chạy toàn luồng trong span gốc `rag.answer`. Sự kiện final có thêm `trace_id` (công khai) và `obs`
        (nội bộ: thời gian từng bước, chunk đã lấy + điểm, model...) để ghi rag_traces."""
        lang = norm_lang(lang) if lang is not None else detect_lang(question, fallback=state.lang)
        root = telemetry.get_tracer().start_span(
            "rag.answer", attributes={"rag.lang": lang, "rag.private_index": private is not None,
                                      **telemetry.content_attrs("rag.question", question)})
        obs: dict = {"stage_ms": {}, "retrieved": [], "model": None, "fallback": None, "provider_failover": False,
                     "cached": False, "ttft_ms": None, "top_score": None}
        trace_id = telemetry.trace_id_hex(root)
        status = "error"
        try:
            async for ev in self._answer(question, state, today=today, private=private,
                                         allow_fallback=allow_fallback, lang=lang,
                                         pctx=telemetry.context_with(root), obs=obs):
                if ev.get("type") == "final":
                    status = ev.get("status", "ok")
                    obs["stage_ms"] = {k: round(v, 2) for k, v in obs["stage_ms"].items()}
                    ev = {**ev, "trace_id": trace_id, "obs": {**obs, "trace_id": trace_id}}
                    self._observe_final(root, ev, obs, lang)
                yield ev
        except BaseException as exc:
            if not isinstance(exc, (GeneratorExit, asyncio.CancelledError)):
                try:  # để API ghi rag_traces cho câu hỏi lỗi
                    exc.rag_obs = {**obs, "trace_id": trace_id}  # type: ignore[attr-defined]
                except AttributeError:
                    pass
                root.record_exception(exc)
                root.set_status(telemetry.trace.Status(telemetry.trace.StatusCode.ERROR, type(exc).__name__))
                telemetry.RAG_ANSWERS.labels("error", lang).inc()
            raise
        finally:
            root.set_attribute("rag.status", status)
            root.end()

    async def answer_retrieval_only(self, question: str, state: ConversationState, *, today: date | None = None,
                                    private: PrivateIndex | None = None, lang: Lang | None = None) -> AsyncIterator[dict]:
        """Chế độ chỉ tra cứu (khi chạm trần chi phí LLM): không gọi bất kỳ LLM nào.

        Cổng an toàn chỉ dùng heuristic; truy vấn là chính câu hỏi (+ bản dịch thuật ngữ nếu hỏi tiếng Anh);
        trả về các nguồn liên quan kèm thông báo rõ ràng, status "retrieval_only" (cost_usd = 0).
        """
        t_start = time.perf_counter()
        today = today or date.today()
        lang = norm_lang(lang) if lang is not None else detect_lang(question, fallback=state.lang)
        state.lang = lang
        decision = self.guard.assess(question)
        detected = detect_lang(question)
        if decision.blocked:
            telemetry.RAG_ANSWERS.labels(BLOCKED_STATUS, lang).inc()
            yield {"type": "final", "answer": msg("blocked_injection", lang), "sources": [], "suggestions": [],
                   "status": BLOCKED_STATUS, "lang": lang, "detected_lang": detected,
                   "security": {"input": decision.public()}, **_usage_summary([], t_start)}
            return
        q = decision.text
        as_of = state.as_of() if state.as_of_date else today
        queries = [q]
        if detected == "en" and (vi := translate_query(q)):
            queries = [vi, q]
        hits, trace = await self.retrieve(queries, as_of, question_for_lookup=q, private=private)
        insufficient = not hits or (not trace.direct and self.cfg.use_rerank and self.reranker is not None
                                    and trace.top_score < self.cfg.min_rerank_score)
        sources = [] if insufficient else await self.build_sources(hits, as_of, private, lang)
        status = "retrieval_only" if sources else "no_basis"
        text = msg(status, lang)
        state.add_user(q)
        state.add_assistant(text, [])
        if sources:
            yield {"type": "sources", "sources": [s.public() for s in sources]}
        telemetry.RAG_ANSWERS.labels(status, lang).inc()
        yield {"type": "final", "answer": text, "disclaimer": msg("disclaimer", lang), "lang": lang,
               "sources": [s.public() for s in sources], "cited": [], "citations": [], "suggestions": [],
               "status": status, "clarify": None, "detected_lang": detected, "trace": trace.__dict__,
               **_usage_summary([], t_start)}

    @staticmethod
    def _observe_final(root, ev: dict, obs: dict, lang: str) -> None:
        status = ev.get("status", "ok")
        telemetry.RAG_ANSWERS.labels(status, lang).inc()
        telemetry.observe_stages(obs["stage_ms"])
        if obs.get("top_score") is not None:
            telemetry.RAG_TOP_SCORE.observe(max(0.0, min(1.0, float(obs["top_score"]))))
        ver = ev.get("verification")
        attrs = {"rag.status": status, "rag.cached": bool(obs.get("cached")),
                 "rag.sources": len(ev.get("sources") or []), "llm.cost_usd": float(ev.get("cost_usd") or 0)}
        if ver is not None:
            attrs["rag.verification.fail_ratio"] = float(ver.get("fail_ratio") or 0)
        if obs.get("model"):
            attrs["gen_ai.response.model"] = obs["model"]
        root.set_attributes(attrs)
        if status in ("error", "llm_unavailable"):
            root.set_status(telemetry.trace.Status(telemetry.trace.StatusCode.ERROR, status))

    async def _answer(self, question: str, state: ConversationState, *, today: date | None, pctx,
                      private: PrivateIndex | None, allow_fallback: bool, lang: Lang, obs: dict,
                      ) -> AsyncIterator[dict]:
        today = today or date.today()
        state.lang = lang
        usage: list[UsageRecord] = []
        t_start = time.perf_counter()
        st_ms: dict[str, float] = obs["stage_ms"]

        # 0. Cổng an toàn: chặn prompt injection rõ ràng trước mọi lệnh gọi LLM sinh câu trả lời.
        with stage("guard", parent=pctx, sink=st_ms) as sp:
            decision, rec = await self.guard.check(question, self.llm)
            sp.set_attributes({"security.action": decision.action, "security.score": float(decision.score)})
            if rec:
                usage.append(rec)
                telemetry.record_llm(rec)
        security: dict = {"input": decision.public()}
        obs["security"] = security
        if decision.blocked:
            log.warning("blocked prompt injection (score=%.2f, reasons=%s)", decision.score, decision.reasons[:5])
            # Không lưu câu hỏi vào bộ nhớ hội thoại (tránh đầu độc các lượt sau).
            yield {"type": "final", "answer": msg("blocked_injection", lang), "sources": [], "suggestions": [],
                   "status": BLOCKED_STATUS, "lang": lang, "detected_lang": detect_lang(question),
                   "security": security, **_usage_summary(usage, t_start)}
            return
        question = decision.text

        # 1. Hiểu câu hỏi
        fields = sorted({d.legal_field for d in self.corpus.docs.values() if d.legal_field})
        with stage("understand", parent=pctx, sink=st_ms) as sp:
            t0 = time.perf_counter()
            u, rec = await understand(self.llm, state, question, fields, today, lang)
            sp.set_attributes({"rag.intent": u.intent, "rag.detected_lang": u.detected_lang})
            if rec:
                usage.append(rec)
                telemetry.record_llm(rec, time.perf_counter() - t0, span=sp, effort=getattr(self.llm, "effort", None),
                                     provider=telemetry.provider_of(self.llm))
                if telemetry.failover_used(self.llm):
                    telemetry.LLM_PROVIDER_FAILOVER.labels("understand").inc()
        state.merge_facts(clean_facts(u.user_facts))
        if u.as_of_date:
            state.as_of_date = u.as_of_date
        as_of = state.as_of() if state.as_of_date else today
        yield {"type": "understanding", "standalone_question": u.standalone_question, "intent": u.intent,
               "as_of_date": as_of.isoformat(), "user_facts": state.user_facts, "lang": lang,
               "detected_lang": u.detected_lang}
        state.add_user(question)

        if u.intent in ("greeting", "out_of_scope"):
            text = msg("greeting" if u.intent == "greeting" else "out_of_scope", lang)
            state.add_assistant(text, [])
            yield {"type": "final", "answer": text, "sources": [], "suggestions": [], "status": u.intent,
                   "lang": lang, "detected_lang": u.detected_lang, **_usage_summary(usage, t_start)}
            return

        # Semantic cache
        # Có tài liệu riêng: chỉ dùng cache trong phạm vi của đúng tổ chức (và phiên bản tài liệu) đó.
        cache_key = as_of.isoformat() if lang == "vi" else f"{as_of.isoformat()}|{lang}"  # câu trả lời theo ngôn ngữ
        cache_scope = PUBLIC_SCOPE if private is None else private.cache_scope
        use_cache = self.cache is not None and bool(cache_scope)
        hit = None
        if use_cache and not state.user_facts and not decision.hardened:
            with stage("cache", parent=pctx, sink=st_ms) as sp:
                hit = await _maybe_await(self.cache.get(u.standalone_question, cache_key, cache_scope))
                sp.set_attribute("rag.cache.hit", hit is not None)
            telemetry.RAG_CACHE.labels("hit" if hit is not None else "miss").inc()
        if hit is not None:
            obs["cached"] = True
            state.add_assistant(hit["answer"], hit.get("citations", []))
            # Giữ đúng thứ tự sự kiện như khi không cache (sources -> token -> final) để client mở bảng nguồn.
            yield {"type": "sources", "sources": hit.get("sources", [])}
            yield {"type": "token", "text": hit["answer"]}
            yield {**hit, "cached": True, "lang": lang, "detected_lang": u.detected_lang,
                   **_usage_summary(usage, t_start)}
            return

        # 2-5. Tìm kiếm
        queries = self.queries_for(u, question)
        boost = state.active_provisions if u.intent == "follow_up" else None
        with stage("retrieve", parent=pctx, sink=st_ms, queries=len(queries)):
            hits, trace = await self.retrieve(queries, as_of, legal_field=u.legal_field,
                                              question_for_lookup=" ".join([question, *u.article_refs]),
                                              boost_provisions=boost, private=private)
        st_ms.update({k: v for k, v in trace.timings_ms.items() if k not in st_ms})
        obs["retrieved"] = [{"chunk_id": h.chunk.chunk_id, "score": round(float(h.score), 4), "source": h.source}
                            for h in hits]
        if self.cfg.use_rerank and self.reranker is not None and hits and not trace.direct:
            obs["top_score"] = round(float(trace.top_score), 4)

        # 6. Đủ căn cứ?
        with stage("sufficiency", parent=pctx, sink=st_ms, threshold=self.cfg.min_rerank_score) as sp:
            insufficient = not hits or (not trace.direct and self.cfg.use_rerank and self.reranker is not None
                                        and trace.top_score < self.cfg.min_rerank_score)
            sp.set_attributes({"rag.top_score": float(trace.top_score), "rag.sufficient": not insufficient})
        if insufficient:
            text = msg("no_basis", lang)
            state.add_assistant(text, [])
            yield {"type": "final", "answer": text, "sources": [], "suggestions": [], "status": "no_basis",
                   "lang": lang, "detected_lang": u.detected_lang, "trace": trace.__dict__,
                   **_usage_summary(usage, t_start)}
            return

        sources = await self.build_sources(hits, as_of, private, lang)
        yield {"type": "sources", "sources": [s.public() for s in sources]}  # hiện bảng nguồn trước khi model viết xong

        # 7. Sinh câu trả lời (stream)
        user_msg = self._answer_input(u, state, sources, as_of, lang, question, boundary=new_boundary(),
                                      hardened=decision.hardened)
        system = harden_system(system_answer(lang), lang)
        domains = allowed_domains({d for s in sources if (d := _host(s.url))})
        # không bao giờ stream ảnh / HTML / liên kết lạ — hay canary / system prompt bị lộ — ra client
        safe_stream = SafeStream(domains, lang, canary=canary(), system=system)
        result = StreamResult()
        buffer = ""
        emitted = 0
        hold = MARKER_HOLD
        stop_emitting = False
        # Span tạo/kết thúc thủ công: khối này có `yield`, không được dùng context manager gắn context.
        gen_span = telemetry.get_tracer().start_span(
            "rag.generate", context=pctx,
            attributes={"rag.stage": "generate", "gen_ai.operation.name": "chat",
                        "gen_ai.request.model": self.llm.small_model, "rag.sources": len(sources)})
        t_gen = time.perf_counter()
        first_token = None
        try:
            async for piece in self.llm.stream_answer(system, user_msg, result):
                if first_token is None:
                    first_token = time.perf_counter() - t_gen
                if stop_emitting:
                    continue
                buffer += piece
                head = buffer.lstrip()
                if not emitted and (NO_BASIS_SENTINEL.startswith(head) or head.startswith(NO_BASIS_SENTINEL)):
                    stop_emitting = head.startswith(NO_BASIS_SENTINEL)  # không có căn cứ: không stream gì
                    continue
                if (cut := find_marker(buffer)) >= 0:
                    if delta := safe_stream.push(buffer[:cut], final=True):
                        yield {"type": "token", "text": delta}
                    stop_emitting = True
                    continue
                safe = len(buffer) - hold
                if safe > emitted:
                    if delta := safe_stream.push(buffer[:safe]):
                        yield {"type": "token", "text": delta}
                    emitted = safe
        except LLMError as exc:  # từ chối / nhà cung cấp sự cố: kết thúc êm, không 500 giữa luồng
            refused = isinstance(exc, LLMRefused)
            log.warning("answer generation failed (%s): %s", type(exc).__name__, exc)
            self._end_generate(gen_span, t_gen, first_token, result.usage or getattr(exc, "usage", None), obs, st_ms,
                               outcome="refused" if refused else "error", exc=exc)
            if result.usage or getattr(exc, "usage", None):
                usage.append(result.usage or exc.usage)
            text = msg("refused" if refused else "llm_unavailable", lang)
            if buffer:  # đã hiện một phần câu trả lời -> thay bằng thông báo
                yield {"type": "replace", "text": text}
            state.add_assistant(text, [])
            yield {"type": "final", "answer": text, "disclaimer": msg("disclaimer", lang),
                   "sources": [s.public() for s in sources], "cited": [], "citations": [], "suggestions": [],
                   "status": "refused" if refused else "llm_unavailable", "clarify": None,
                   "lang": lang, "detected_lang": u.detected_lang,
                   "trace": trace.__dict__, **_usage_summary(usage, t_start)}
            return
        except BaseException as exc:
            cancelled = isinstance(exc, (GeneratorExit, asyncio.CancelledError))
            self._end_generate(gen_span, t_gen, first_token, result.usage, obs, st_ms,
                               outcome="cancelled" if cancelled else "error", exc=exc)
            raise
        self._end_generate(gen_span, t_gen, first_token, result.usage, obs, st_ms, outcome="ok")
        if is_no_basis(result.text):
            # Model báo không nguồn nào trả lời được: cùng thông báo và trạng thái như khi điểm tìm kiếm dưới ngưỡng,
            # không kèm nguồn (các nguồn đã gửi ở sự kiện "sources" không liên quan tới câu hỏi).
            if result.usage:
                usage.append(result.usage)
            text = msg("no_basis", lang)
            state.add_assistant(text, [])
            yield {"type": "sources", "sources": []}
            yield {"type": "final", "answer": text, "sources": [], "cited": [], "citations": [], "suggestions": [],
                   "status": "no_basis", "lang": lang, "detected_lang": u.detected_lang, "trace": trace.__dict__,
                   **_usage_summary(usage, t_start)}
            return
        if not stop_emitting and (delta := safe_stream.push(buffer, final=True)):
            yield {"type": "token", "text": delta}
        if result.usage:
            usage.append(result.usage)
        answer_text, suggestions = split_answer_and_suggestions(result.text)
        if NO_BASIS_SENTINEL in answer_text:  # dòng báo không có căn cứ lẫn sau một phần câu trả lời: bỏ dòng đó
            answer_text = answer_text.replace(NO_BASIS_SENTINEL, "").strip()
            safe_stream.dirty = True
        report = safe_stream.report
        answer_text = sanitize_markdown(answer_text, domains, lang, report)
        suggestions = [sanitize_markdown(x, domains, lang, report) for x in suggestions]

        # Model lặp lại lệnh bị chèn trong nguồn nghi vấn (prompt injection gián tiếp): bỏ các câu đó.
        if snippets := injected_snippets([s.article_text for s in sources if s.injection_score >= 0.35]):
            answer_text, removed = strip_injected_echo(answer_text, snippets)
            if removed:
                report.add("injected_echo_removed")
                safe_stream.dirty = True  # đã stream phần bị bỏ -> gửi lại bản đã lọc

        # Lộ system prompt / canary: thay toàn bộ câu trả lời.
        if leak := detect_leak(answer_text, system, canary()):
            log.warning("system prompt leakage blocked: %s", leak)
            text = msg("blocked_injection", lang)
            yield {"type": "replace", "text": text}
            state.add_assistant(text, [])
            security["output"] = leak + report.findings
            yield {"type": "final", "answer": text, "disclaimer": msg("disclaimer", lang),
                   "sources": [s.public() for s in sources], "cited": [], "citations": [], "suggestions": [],
                   "status": BLOCKED_STATUS, "clarify": None, "lang": lang, "detected_lang": u.detected_lang,
                   "trace": trace.__dict__, "security": security, **_usage_summary(usage, t_start)}
            return
        if safe_stream.dirty:
            yield {"type": "replace", "text": answer_text}

        # 8. Kiểm chứng trích dẫn
        src_texts = [s.article_text for s in sources]
        known = article_numbers([s.citation for s in sources] + src_texts)
        labels = [f"{s.citation}\n{s.citation_en}" for s in sources]
        with stage("verify_citations", parent=pctx, sink=st_ms) as sp:
            ver = verify(answer_text, src_texts, self.reranker, support_threshold=self.cfg.support_threshold,
                         lang=lang, known_articles=known, labels=labels)
            sp.set_attributes(_ver_attrs(ver))
        status = "ok"
        if allow_fallback and ver.fail_ratio > self.cfg.max_fail_ratio:
            regenerated = False
            with stage("fallback", parent=pctx, sink=st_ms, model=self.llm.fallback_model) as sp:
                t0 = time.perf_counter()
                try:
                    regen, rec = await self.llm.complete(system, user_msg, model=self.llm.fallback_model,
                                                         purpose="answer_fallback", max_tokens=8000)
                    usage.append(rec)
                    telemetry.record_llm(rec, time.perf_counter() - t0, span=sp,
                                         provider=telemetry.provider_of(self.llm),
                                         request_model=self.llm.fallback_model)
                    answer2, sugg2 = split_answer_and_suggestions(regen)
                    answer2 = sanitize_markdown(answer2, domains, lang, report)
                    sugg2 = [sanitize_markdown(x, domains, lang, report) for x in sugg2]
                    ver2 = verify(answer2, src_texts, self.reranker, support_threshold=self.cfg.support_threshold,
                                  lang=lang, known_articles=known, labels=labels)
                    if (answer2.strip() and ver2.checked and ver2.fail_ratio <= ver.fail_ratio
                            and not detect_leak(answer2, system, canary())):
                        answer_text, suggestions, ver, status = answer2, sugg2 or suggestions, ver2, "regenerated"
                        regenerated = True
                    obs["fallback"] = "accepted" if regenerated else "rejected"
                except Exception as exc:  # noqa: BLE001
                    log.warning("fallback generation failed: %s", exc)
                    obs["fallback"] = "error"
                    sp.record_exception(exc)
                sp.set_attribute("rag.fallback.outcome", obs["fallback"])
            telemetry.RAG_FALLBACK.labels(obs["fallback"]).inc()
            if regenerated:
                yield {"type": "replace", "text": answer_text}
        telemetry.RAG_VERIFICATION.labels(_ver_outcome(ver, status)).inc()
        if ver.failed:
            telemetry.RAG_UNSUPPORTED_SENTENCES.inc(len(ver.failed))
        if ver.failed:
            answer_text = mark_unverified(answer_text, ver, msg("unverified_marker", lang))
            status = status if status != "ok" else "partially_verified"

        suggestions = filter_answerable(suggestions, self._quick_score, self.cfg.suggest_threshold)
        verified = ver.cited_indices
        citations = [pid for s in sources if s.n in verified for pid in s.provision_ids]
        # Một cách đánh số cho mọi nơi (chat, trang chia sẻ, PDF/DOCX): nguồn được trích lên đầu, theo thứ tự [n] xuất
        # hiện; "cited" = mọi nguồn có [n] trong câu trả lời (kể cả câu chưa kiểm chứng), phần còn lại là nguồn liên quan.
        n_cited = len(cited_in_order(answer_text, len(sources)))
        renumbered, order = renumber_citations(answer_text, len(sources))
        if order != [s.n for s in sources]:
            by_n = {s.n: s for s in sources}
            sources = [replace(by_n[old], n=i + 1) for i, old in enumerate(order)]
        if renumbered != answer_text:
            answer_text = renumbered
            yield {"type": "replace", "text": answer_text}
        cited = list(range(1, n_cited + 1))
        state.add_assistant(answer_text, citations)

        final = {
            "type": "final", "answer": answer_text, "disclaimer": msg("disclaimer", lang), "lang": lang,
            "sources": [s.public() for s in sources], "cited": cited, "citations": citations,
            "suggestions": suggestions, "status": status,
            "clarify": ({"question": u.clarify_question, "options": u.clarify_options[:3]}
                        if u.missing_info and u.clarify_question else None),
            "verification": _ver_summary(ver), "trace": trace.__dict__,
        }
        security["output"] = report.findings
        security["flagged_sources"] = [s.n for s in sources if s.injection_score >= 0.4]
        if report.findings or security["flagged_sources"]:
            log.info("security: output=%s flagged_sources=%s", report.findings, security["flagged_sources"])
        detected = {"detected_lang": u.detected_lang, "security": security}  # theo câu hỏi, không lưu vào cache
        if (use_cache and status == "ok" and not state.user_facts
                and not decision.hardened and not report.findings):
            await _maybe_await(self.cache.put(u.standalone_question, cache_key, {s.doc_id for s in sources}, final,
                                              cache_scope))
        yield {**final, **detected, **_usage_summary(usage, t_start)}

        # Tóm tắt hội thoại cũ (sau khi đã trả lời xong, không làm chậm người dùng)
        if state.needs_summary():
            try:
                old = "\n".join(f"{t.role}: {escape_tags(t.content)}" for t in state.pending_summary)
                summary, rec = await self.llm.complete(system_summarize(lang), f"{state.summary}\n{old}",
                                                       purpose="summary", max_tokens=600)
                # Tóm tắt được đưa lại vào mọi lượt sau: bỏ câu giống chỉ dẫn, thoát thẻ.
                state.summary, state.pending_summary = sanitize_memory(summary), []
                usage.append(rec)
                telemetry.record_llm(rec)
            except Exception as exc:  # noqa: BLE001
                log.warning("summary failed: %s", exc)

    def _end_generate(self, span, t_gen: float, first_token: float | None, rec, obs: dict, st_ms: dict,
                      *, outcome: str, exc: BaseException | None = None) -> None:
        elapsed = time.perf_counter() - t_gen
        st_ms["generate"] = st_ms.get("generate", 0.0) + elapsed * 1000
        failover = telemetry.failover_used(self.llm)
        obs["provider_failover"] = obs["provider_failover"] or failover
        if failover:
            telemetry.LLM_PROVIDER_FAILOVER.labels("answer").inc()
        attrs = {"llm.outcome": outcome, "llm.provider_failover": failover}
        if first_token is not None:
            obs["ttft_ms"] = round(first_token * 1000, 1)
            attrs["gen_ai.server.time_to_first_token"] = first_token
        if rec is not None:
            obs["model"] = rec.model
            telemetry.record_llm(rec, elapsed, outcome=outcome, span=span, effort=getattr(self.llm, "effort", None),
                                 provider=telemetry.provider_of(self.llm), request_model=self.llm.small_model)
            if first_token is not None:
                telemetry.LLM_TTFT.labels(rec.model).observe(first_token)
        else:
            telemetry.LLM_REQUESTS.labels(self.llm.small_model, "answer", outcome).inc()
        if isinstance(exc, LLMRefused):
            attrs["llm.refusal"] = True
            attrs["llm.refusal.category"] = exc.category or ""
        elif exc is not None and outcome == "error":
            span.record_exception(exc)
            span.set_status(telemetry.trace.Status(telemetry.trace.StatusCode.ERROR, type(exc).__name__))
        span.set_attributes(attrs)
        span.end()

    def _answer_input(self, u: QueryUnderstanding, state: ConversationState, sources: list[Source], as_of: date,
                      lang: str = "vi", question: str = "", *, boundary: str = "", hardened: bool = False) -> str:
        """Tin nhắn user cho bước sinh câu trả lời. Mọi phần do người dùng / tài liệu kiểm soát đều được thoát thẻ;
        nguồn được spotlight theo `boundary` (mã ngẫu nhiên theo câu hỏi)."""
        en = lang == "en"
        parts = [format_sources([(s.citation, _validity_for_model(s, lang), s.article_text, s.citation_en if en else "")
                                 for s in sources], boundary=boundary)]
        parts.append(f"Ngôn ngữ trả lời: {LANG_NAMES[norm_lang(lang)]}")
        parts.append(f"Ngày áp dụng: {as_of.strftime('%d/%m/%Y')}")
        if state.user_facts:
            parts.append("Dữ kiện người dùng đã cho: " + "; ".join(escape_tags(f) for f in state.user_facts))
        if u.missing_info and u.clarify_question:
            parts.append(f"<hoi_lai>{escape_tags(u.clarify_question)}</hoi_lai>")
        if hardened:
            parts.append(hardening_note(lang))
        parts.append(f"Câu hỏi: {escape_tags(u.standalone_question)}")
        if question and question.strip() != u.standalone_question.strip() and (en or u.detected_lang == "en"):
            parts.append(f"<cau_hoi_goc>{escape_tags(question.strip())}</cau_hoi_goc>")
        return "\n\n".join(parts)

    def _quick_score(self, q: str) -> float:
        if detect_lang(q) == "en":  # gợi ý tiếng Anh: chấm trên thuật ngữ tiếng Việt tương ứng
            q = translate_query(q) or q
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


def _validity_for_model(s: Source, lang: str) -> str:
    """Nhãn hiệu lực kèm ngày bắt đầu áp dụng: khi hai nguồn nêu hai mức khác nhau cho cùng một việc (Luật ghi
    3,6 triệu, Nghị quyết 954/2020 điều chỉnh thành 4,4 triệu), model chọn được mức áp dụng muộn nhất."""
    if not s.valid_from:
        return s.validity
    d = date.fromisoformat(s.valid_from).strftime("%d/%m/%Y")
    return f"{s.validity}; {msg('validity_from', lang, date=d)}"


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


def _ver_attrs(v: VerificationResult) -> dict:
    return {"rag.verification.checked": len(v.checked),
            "rag.verification.failed": len(v.failed), "rag.verification.fail_ratio": round(v.fail_ratio, 3),
            "rag.verification.support_unchecked": v.support_unchecked}


def _ver_outcome(v: VerificationResult, status: str) -> str:
    """verified: mọi câu có căn cứ; partial: một số câu không; unchecked: không có câu nào để kiểm."""
    if not v.checked:
        return "unchecked"
    if status == "regenerated":
        return "regenerated_partial" if v.failed else "regenerated_verified"
    return "partial" if v.failed else "verified"


def _host(url: str) -> str:
    from urllib.parse import urlsplit

    try:
        return (urlsplit(url).hostname or "") if url else ""
    except ValueError:
        return ""


def _ver_summary(v: VerificationResult) -> dict:
    return {"fail_ratio": round(v.fail_ratio, 3), "checked": len(v.checked),
            "support_unchecked": v.support_unchecked,
            "failed": [{"text": s.text, "reasons": s.reasons} for s in v.failed]}


def _usage_summary(usage: list[UsageRecord], t_start: float) -> dict:
    return {
        "usage": [u.__dict__ | {"cost_usd": round(u.cost_usd, 6)} for u in usage],
        "cost_usd": round(sum(u.cost_usd for u in usage), 6),
        "latency_ms": round((time.perf_counter() - t_start) * 1000, 1),
    }
