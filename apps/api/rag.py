"""Pipeline RAG dùng chung (singleton, dựng lúc khởi động) + chỉ mục tài liệu riêng theo tổ chức.

Tài liệu người dùng tải lên là dữ liệu KHÔNG tin cậy: chỉ được cắt thành Corpus riêng của tổ chức đó
(có "Điều" -> phân tích cấu trúc; không -> cắt theo đoạn/ngữ nghĩa) và prompt đã bọc mọi nguồn trong thẻ <nguon>.
Chỉ mục riêng chỉ dựng từ legal_documents của đúng tổ chức (đọc trong tenant_tx), không bao giờ dùng chung.
"""
from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from apps.api.settings import Settings
from core.cache import PgSemanticCache, SemanticCache
from core.corpus import Corpus
from core.models import Chunk, DocType, Document, ValidityStatus
from core.pipeline import PrivateIndex, RAGConfig, RAGPipeline
from core.retrieval.dense import HashingEmbedder, TEIEmbedder
from core.retrieval.rerank import LexicalReranker, TEIReranker
from core.retrieval.search import HybridRetriever
from core.security import THRESHOLD_FLAG, detect

log = logging.getLogger(__name__)

RE_DIEU = re.compile(r"(?m)^\s*Điều\s+\d+")
MAX_PRIVATE_INDEXES = 200
RELOAD_CHANNEL = "corpus:reload"
CHANGED_KEY = "corpus:changed"


def build_embedder(settings: Settings):
    if settings.EMBEDDER == "tei":
        return TEIEmbedder(settings.TEI_EMBED_URL)
    if settings.EMBEDDER == "st":  # bge-m3 chạy trong tiến trình (cần nhóm phụ thuộc local-models)
        from core.retrieval.local_models import SentenceTransformerEmbedder
        return SentenceTransformerEmbedder()
    return HashingEmbedder()


def build_reranker(settings: Settings):
    if settings.RERANKER == "tei":
        return TEIReranker(settings.TEI_RERANK_URL)
    if settings.RERANKER == "st":  # bge-reranker-v2-m3 chạy trong tiến trình
        from core.retrieval.local_models import CrossEncoderReranker
        return CrossEncoderReranker()
    return LexicalReranker()


def build_llm(settings: Settings):
    """LLM qua core.llm.build_llm_from_env (có FailoverLLM nếu cấu hình LLM_SECONDARY); offline khi không có khóa."""
    from core.llm_offline import OfflineLLM

    provider = settings.llm_provider
    if provider not in ("anthropic", "openai"):
        return OfflineLLM()
    import os

    from core.llm import build_llm_from_env

    # SDK đọc khóa từ biến môi trường; .env chỉ nạp vào Settings nên chuyển sang đây.
    if provider == "anthropic" and settings.ANTHROPIC_API_KEY:
        os.environ.setdefault("ANTHROPIC_API_KEY", settings.ANTHROPIC_API_KEY)
    elif provider == "openai" and settings.OPENAI_API_KEY:
        os.environ.setdefault("OPENAI_API_KEY", settings.OPENAI_API_KEY)
    return build_llm_from_env(settings.llm_env())


def rag_config(settings: Settings) -> RAGConfig:
    cfg = RAGConfig(min_rerank_score=settings.min_rerank_score)
    if settings.USE_DEFINITIONS is not None:
        cfg.use_definitions = settings.USE_DEFINITIONS
    return cfg


def private_corpus(rows: list, embedder) -> Corpus:
    """Dựng Corpus riêng từ các dòng legal_documents (doc_id, title, raw_text, created/updated)."""
    from core.ingest.chunk import semantic_chunk

    corpus = Corpus()
    for r in rows:
        text = r["raw_text"] or ""
        doc = Document(doc_id=r["doc_id"], title=r["title"], doc_type=DocType.KHAC,
                       status=ValidityStatus.CON_HIEU_LUC, legal_field="", source_url="")
        before = len(corpus.chunks)
        if RE_DIEU.search(text):
            try:
                corpus.add_document(doc, text)
            except Exception as exc:  # noqa: BLE001 - tài liệu lạ không được làm hỏng cả chỉ mục
                log.warning("phân tích cấu trúc tài liệu riêng thất bại, cắt theo đoạn: %s", exc)
        if len(corpus.chunks) == before:
            corpus.docs[doc.doc_id] = doc
            blocks = semantic_chunk(text, embedder.embed) if text.strip() else []
            for i, block in enumerate(blocks, 1):
                cid = f"{doc.doc_id}:P{i}"
                corpus.articles[cid] = block
                corpus._put_chunk(Chunk(
                    chunk_id=cid, provision_id=cid, doc_id=doc.doc_id, dieu_id=cid, text=block,
                    breadcrumb=f"{doc.title} › Đoạn {i}", citation=f"Đoạn {i} tài liệu {doc.title}",
                    source_doc_id=doc.doc_id, kind="unstructured", rank=9))
    # Tài liệu tải lên là kênh prompt injection gián tiếp: chấm từng chunk. Chunk nghi vấn vẫn được tìm và trích
    # dẫn, nhưng được datamark + gắn canh_bao khi đưa vào model (core.generation.prompts.format_sources).
    for c in corpus.chunks.values():
        c.injection_score = detect(c.text).score
    return corpus


@dataclass
class PreparedDoc:
    """Tài liệu riêng đã cắt + chấm điểm + embed, sẵn sàng ghi vào Postgres."""
    corpus: Corpus
    vectors: object  # np.ndarray (chunks x 1024) hoặc None
    chunks: int
    flagged: int
    injection_score: float


@dataclass
class _Cached:
    version: tuple
    index: PrivateIndex | None


class RagService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.corpus_loaded = False
        self.corpus_updated_at: str | None = None  # ISO 8601 UTC: lần cuối kho văn bản công khai được dựng/cập nhật
        self.corpus_version = ""  # phiên bản kho công khai, giống nhau giữa các replica (khóa semantic cache)
        self.pipeline: RAGPipeline | None = None
        self.embedder = None
        self._private: dict[str, _Cached] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._pool = None
        self._private_emb = None
        self.on_reload = None  # async callable: huỷ cache đọc phụ thuộc corpus (apps/api/main.py)
        # async callable -> {(src, dst, type): verified}: quyết định duyệt cạnh graph (bảng legal_edge_reviews)
        self.edge_reviews = None
        self.graph = None  # Neo4jGraph khi GRAPH_STORE=neo4j
        self.graph_ready = settings.GRAPH_STORE == "memory"

    async def start(self) -> None:
        """Dựng pipeline lúc khởi động (corpus từ file hoặc Postgres, retriever trong bộ nhớ hoặc Postgres)."""
        s = self.settings
        if s.is_prod and (s.CORPUS_SOURCE != "postgres" or s.EMBEDDER == "hashing"):
            log.warning("ENV=prod nhưng CORPUS_SOURCE=%s, EMBEDDER=%s: production nên chạy docker-compose.prod.yml "
                        "(kho văn bản từ Postgres, TEI)", s.CORPUS_SOURCE, s.EMBEDDER)
        self.embedder = build_embedder(s)
        if s.GRAPH_STORE == "neo4j":
            from core.store.neo4j_graph import Neo4jGraph

            self.graph = Neo4jGraph.from_settings(s)
        corpus, retriever = await self._build_public()
        if s.CORPUS_SOURCE == "postgres" and not corpus.docs:
            log.error("kho văn bản trong Postgres rỗng: chạy `make prod-load-corpus` (scripts/load_corpus.py); "
                      "/readyz trả 503 cho tới khi có dữ liệu")
        self.pipeline = RAGPipeline(corpus, retriever, build_llm(s), build_reranker(s),
                                    rag_config(s),
                                    cache=await self._build_cache(), graph=self.graph)
        if self.pipeline.cache is not None:
            self.pipeline.cache.set_version(self.corpus_version)
        log.info("RAG sẵn sàng: %d văn bản, %d chunk, LLM=%s, retriever=%s", len(corpus.docs), len(corpus.chunks),
                 s.llm_provider, s.RETRIEVER)

    async def _build_cache(self):
        """Semantic cache: bảng Postgres dùng chung giữa các replica (mặc định), trong bộ nhớ (dev/test), hoặc tắt."""
        kind = self.settings.SEMANTIC_CACHE
        if kind == "postgres":
            return PgSemanticCache(await self._pg_pool(), self.embedder)
        if kind == "memory":
            return SemanticCache(self.embedder)
        return None

    async def _pg_pool(self):
        if self._pool is None:
            from core.store.postgres import create_pool

            self._pool = await create_pool(self.settings.DATABASE_URL, max_size=5)
        return self._pool

    async def _build_public(self):
        s = self.settings
        if s.CORPUS_SOURCE == "postgres":
            from core.store.postgres import load_corpus_from_postgres

            pool = await self._pg_pool()
            corpus = await load_corpus_from_postgres(pool)
            self.corpus_loaded = bool(corpus.docs)
            self.corpus_updated_at = datetime.now(UTC).isoformat(timespec="seconds")
            row = await pool.fetchrow("SELECT count(*) AS n, max(updated_at) AS t FROM legal_documents "
                                      "WHERE org_id IS NULL")
            self.corpus_version = f"pg:{row['n']}:{row['t'].isoformat() if row['t'] else ''}"
        else:
            path = Path(s.CORPUS_PATH)
            corpus = await asyncio.to_thread(Corpus.load, path) if path.exists() else Corpus()
            self.corpus_loaded = path.exists()
            self.corpus_version = f"file:{path.stat().st_mtime_ns}:{path.stat().st_size}" if path.exists() else "file:"
            self.corpus_updated_at = (datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(timespec="seconds")
                                      if path.exists() else None)
            if not path.exists():
                log.warning("không thấy %s: chạy với kho văn bản rỗng (python -m core.ingest.cli)", path)
        if self.graph is None:
            await self._apply_edge_reviews(corpus)
        else:
            await self._prepare_graph(corpus)
        if s.RETRIEVER == "postgres":
            from core.store.postgres import PgRetriever, pad_embedder

            # Dùng lại embedder của pipeline (không nạp bge-m3 hai lần với EMBEDDER=st).
            retriever = PgRetriever(await self._pg_pool(), pad_embedder(self.embedder))
        else:
            retriever = await asyncio.to_thread(HybridRetriever, corpus, self.embedder)
        return corpus, retriever

    async def _prepare_graph(self, corpus: Corpus) -> None:
        """Kho từ file: đồng bộ graph theo corpus (chỉ văn bản đổi). Kho Postgres: loader đã nạp, chỉ kiểm tra đủ."""
        if self.settings.CORPUS_SOURCE == "file" and corpus.docs:
            reviews = await self.edge_reviews() if self.edge_reviews is not None else {}
            log.info("graph Neo4j: %s", await self.graph.sync(corpus, reviews=reviews))
            corpus.edges, corpus.uncertain_edges = [], []   # Neo4j là nguồn duy nhất, không giữ bản sao trong RAM
            corpus._index_edges()
        await self.check_graph(corpus)

    async def check_graph(self, corpus: Corpus | None = None) -> bool:
        """Mọi văn bản trong kho đã có trong graph chưa (cho /readyz)."""
        if self.graph is None:
            return True
        corpus = corpus or (self.pipeline.corpus if self.pipeline else None)
        docs = set(corpus.docs) if corpus else set()
        missing = docs - await self.graph.document_ids()
        self.graph_ready = bool(docs) and not missing   # kho rỗng: chưa có gì để trả lời, không báo sẵn sàng
        if missing:
            log.error("Neo4j thiếu graph của %d/%d văn bản: chạy scripts/load_corpus.py (make prod-load-corpus)",
                      len(missing), len(corpus.docs))
        return self.graph_ready

    async def _apply_edge_reviews(self, corpus: Corpus) -> None:
        if self.edge_reviews is None:
            return
        from core.graph.review import apply_edge_reviews

        try:
            res = apply_edge_reviews(corpus, await self.edge_reviews())
            if res["approved"] or res["rejected"]:
                log.info("duyệt cạnh graph: %d cạnh được dùng, %d cạnh bị bỏ", res["approved"], res["rejected"])
        except Exception as exc:  # noqa: BLE001 - thiếu bảng/DB lỗi: chạy với graph gốc
            log.warning("không áp được quyết định duyệt cạnh graph: %s", exc)

    async def refresh_edge_reviews(self) -> None:
        """Áp quyết định duyệt cạnh mới lên corpus đang chạy (không dựng lại chỉ mục)."""
        if self.pipeline is not None:
            if self.graph is None:   # Neo4j: quyết định đã ghi thẳng lên cạnh, chỉ cần xóa cache
                await self._apply_edge_reviews(self.pipeline.corpus)
            if self.on_reload is not None:
                await self.on_reload()

    async def reload(self, changed_docs: set[str] | None = None) -> None:
        """Nạp lại kho văn bản công khai (sau job cập nhật) và xóa semantic cache của văn bản đổi."""
        corpus, retriever = await self._build_public()
        p = self.pipeline
        p.corpus, p.retriever = corpus, retriever
        if p.cache is not None:
            p.cache.set_version(self.corpus_version)
            res = p.cache.invalidate_docs(changed_docs) if changed_docs else p.cache.clear()
            n = await res if asyncio.iscoroutine(res) else res
            log.info("đã nạp lại corpus: %d văn bản; xóa %d mục cache", len(corpus.docs), n)
        if self.on_reload is not None:
            await self.on_reload()

    async def listen_reload(self, redis) -> None:
        """Nghe kênh `corpus:reload` (core/ingest/update_job.py); chạy nền suốt vòng đời app."""
        import json as _json

        while True:
            try:
                pubsub = redis.pubsub()
                await pubsub.subscribe(RELOAD_CHANNEL)
                async for msg in pubsub.listen():
                    if msg.get("type") != "message":
                        continue
                    try:
                        data = _json.loads(msg.get("data") or "{}")
                    except ValueError:
                        data = {}
                    if data.get("edge_reviews"):  # trang quản trị vừa duyệt cạnh graph
                        await self.refresh_edge_reviews()
                        continue
                    changed = set(data.get("doc_ids") or []) | set(data.get("removed_docs") or [])
                    changed |= set(await redis.smembers(CHANGED_KEY) or [])
                    await self.reload(changed)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - mất kết nối Redis: thử lại
                log.warning("nghe %s lỗi: %s; thử lại sau 5 giây", RELOAD_CHANNEL, exc)
                await asyncio.sleep(5)

    async def close(self) -> None:
        if self.graph is not None:
            await self.graph.close()
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    # ------------------------------------------------------------------ tài liệu riêng
    def private_embedder(self):
        """Embedder cho chunk tài liệu riêng lưu trong legal_chunks (cột vector(1024)): embedder của dịch vụ, đệm 0 nếu
        ít chiều hơn. Đổi EMBEDDER thì phải embed lại tài liệu riêng (vector cũ khác không gian)."""
        from core.store.postgres import EMBED_DIM, PaddedEmbedder

        if self._private_emb is None:
            self._private_emb = PaddedEmbedder(self.embedder, EMBED_DIM)
        return self._private_emb

    def prepare_document(self, raw_text: str, doc_id: str, title: str) -> PreparedDoc:
        """Cắt + chấm điểm chèn lệnh + embed một tài liệu riêng (chạy trong thread, trước khi mở transaction)."""
        corpus = private_corpus([{"doc_id": doc_id, "title": title, "raw_text": raw_text}], self.embedder)
        chunks = list(corpus.chunks.values())
        scores = [c.injection_score for c in chunks]
        vectors = self.private_embedder().embed([c.embed_text for c in chunks]) if chunks else None
        return PreparedDoc(corpus, vectors, len(chunks), sum(x >= THRESHOLD_FLAG for x in scores),
                           max(scores, default=0.0))

    @staticmethod
    async def store_document(conn, org_id: str, prepared: PreparedDoc) -> int:
        """Ghi chunk + embedding của tài liệu đã chuẩn bị (trong transaction tenant_tx đang mở)."""
        from core.store.postgres import store_org_chunks

        if not prepared.chunks:
            return 0
        return await store_org_chunks(conn, prepared.corpus, prepared.vectors, org_id=org_id)

    async def _backfill(self, db, org_id: str) -> None:
        """Tài liệu tải lên trước khi chunk được lưu trong Postgres (chưa có dòng legal_chunks): cắt + embed một lần,
        giữ khóa theo tổ chức để các replica không làm trùng."""
        async with db.tenant_tx(org_id) as conn:
            rows = await conn.fetch(
                "SELECT doc_id, title, raw_text FROM legal_documents d WHERE org_id = $1 AND NOT EXISTS "
                "(SELECT 1 FROM legal_chunks c WHERE c.org_id = d.org_id AND c.doc_id = d.doc_id)", org_id)
        for r in rows:
            prepared = await asyncio.to_thread(self.prepare_document, r["raw_text"] or "", r["doc_id"], r["title"])
            if not prepared.chunks:
                continue
            async with db.tenant_tx(org_id) as conn:
                await conn.execute("SELECT pg_advisory_xact_lock(hashtext($1))", f"docidx:{org_id}")
                todo = await conn.fetchval(
                    "SELECT NOT EXISTS (SELECT 1 FROM legal_chunks WHERE org_id = $1 AND doc_id = $2) "
                    "AND EXISTS (SELECT 1 FROM legal_documents WHERE org_id = $1 AND doc_id = $2)", org_id, r["doc_id"])
                if todo:
                    await self.store_document(conn, org_id, prepared)
                    log.info("đã lưu %d chunk cho tài liệu riêng %s", prepared.chunks, r["doc_id"])

    async def private_index(self, db, org_id: str) -> PrivateIndex | None:
        """Chỉ mục tài liệu riêng (đã duyệt) của tổ chức. Chunk + embedding nằm trong Postgres; mỗi replica chỉ giữ
        bản văn bản (không embedding) theo phiên bản (số tài liệu, lần sửa cuối) để dựng nguồn trích dẫn."""
        org_id = str(org_id)
        async with db.tenant_tx(org_id) as conn:
            ver = await conn.fetchrow(
                "SELECT count(*) FILTER (WHERE review_status = 'approved') AS n, count(*) AS total, "
                "max(updated_at) AS t, bool_or(NOT EXISTS (SELECT 1 FROM legal_chunks c WHERE c.org_id = d.org_id "
                "AND c.doc_id = d.doc_id)) AS missing FROM legal_documents d WHERE org_id = $1", org_id)
        if ver["missing"]:
            await self._backfill(db, org_id)
        version = (ver["n"], ver["total"], ver["t"], bool(ver["missing"]))
        hit = self._private.get(org_id)
        if hit and hit.version == version:
            return hit.index
        lock = self._locks.setdefault(org_id, asyncio.Lock())
        async with lock:
            hit = self._private.get(org_id)
            if hit and hit.version == version:
                return hit.index
            index = None
            if ver["n"]:
                from core.store.postgres import PgOrgRetriever, load_org_corpus

                async with db.tenant_tx(org_id) as conn:
                    corpus = await load_org_corpus(conn, org_id)
                for c in corpus.chunks.values():
                    c.injection_score = detect(c.text).score
                stamp = ver["t"].isoformat() if ver["t"] else ""
                index = PrivateIndex(corpus, PgOrgRetriever(db.tenant_tx, org_id, self.private_embedder()),
                                     cache_scope=f"org:{org_id}:{ver['n']}:{ver['total']}:{stamp}")
            self._private.pop(org_id, None)
            if len(self._private) >= MAX_PRIVATE_INDEXES:
                self._private.pop(next(iter(self._private)))
            self._private[org_id] = _Cached(version, index)
            return index

    def invalidate(self, org_id) -> None:
        self._private.pop(str(org_id), None)
