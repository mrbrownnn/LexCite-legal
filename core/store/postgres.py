"""Kho văn bản trên Postgres: nạp Corpus, tìm kiếm lai (full-text + pgvector), graph bằng recursive CTE.

Bảng (db/migrations/001_init.sql): legal_documents, legal_chunks (tokens + tsv sinh tự động,
embedding vector(1024)), legal_articles, legal_edges. Kho công khai có org_id NULL; tài liệu riêng
của tổ chức có org_id.

Embedding:
- TEI_EMBED_URL được đặt (EMBEDDER=tei): TEIEmbedder (BAAI/bge-m3, 1024 chiều) — dùng cho production.
- Ngược lại: HashingEmbedder (512 chiều) được đệm số 0 lên 1024 chiều để vừa cột vector(1024).
  Đệm 0 giữ nguyên cosine nên kết quả giống hệt bản trong bộ nhớ. CHỈ DÙNG CHO DEV/TEST/CI:
  embedding băm không hiểu ngữ nghĩa; đừng chạy production với nó.
  Lưu ý: khi đổi embedder phải nạp lại toàn bộ (`load_corpus_to_postgres(..., reembed=True)`),
  vì vector cũ và mới không cùng không gian.

RLS: các bảng legal_* bật FORCE ROW LEVEL SECURITY. Job nạp dữ liệu đặt `app.bypass_rls = 'on'`
(set_config cục bộ trong transaction); truy vấn tìm kiếm đặt `app.org_id` để thấy tài liệu riêng.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import uuid
from collections.abc import Sequence
from typing import Any

import numpy as np

from core.corpus import Corpus
from core.models import Chunk, DocType, Document, Edge, EdgeType, ScoredChunk, ValidityStatus
from core.retrieval.dense import Embedder, HashingEmbedder, TEIEmbedder
from core.retrieval.fusion import rrf
from core.retrieval.search import SearchFilters
from core.text.normalize import word_tokenize

EMBED_DIM = 1024
_NULL_ORG = "00000000-0000-0000-0000-000000000000"
_ORG_KEY = f"COALESCE(org_id, '{_NULL_ORG}'::uuid)"
AMEND_TYPES = (EdgeType.SUA_DOI_BO_SUNG, EdgeType.THAY_THE, EdgeType.BAI_BO)


# ---------------------------------------------------------------- cấu hình / kết nối
def _cfg(settings: Any, name: str, default: str = "") -> str:
    """Đọc cấu hình từ object settings (thuộc tính HOA hoặc thường) rồi tới biến môi trường."""
    if settings is not None and not isinstance(settings, str):
        for attr in (name.upper(), name.lower()):
            v = getattr(settings, attr, None)
            if v not in (None, ""):
                return str(v)
    return os.getenv(name.upper(), default)


def _dsn(settings_or_dsn: Any) -> str:
    dsn = settings_or_dsn if isinstance(settings_or_dsn, str) else _cfg(settings_or_dsn, "DATABASE_URL")
    if not dsn:
        raise RuntimeError("thiếu DATABASE_URL")
    # asyncpg không hiểu tiền tố kiểu SQLAlchemy.
    return dsn.replace("postgresql+asyncpg://", "postgresql://").replace("postgres+asyncpg://", "postgresql://")


class PaddedEmbedder:
    """Bọc một embedder có số chiều nhỏ hơn và đệm 0 lên `dim` (giữ nguyên cosine). Chỉ cho dev."""

    def __init__(self, inner: Embedder, dim: int = EMBED_DIM):
        if inner.dim > dim:
            raise ValueError(f"embedder {inner.dim} chiều lớn hơn cột vector({dim})")
        self.inner, self.dim = inner, dim

    def embed(self, texts: list[str]) -> np.ndarray:
        m = self.inner.embed(texts)
        if m.shape[1] == self.dim:
            return m
        return np.pad(m, ((0, 0), (0, self.dim - m.shape[1]))).astype(np.float32)


def pad_embedder(inner: Embedder) -> Embedder:
    """Dùng lại một embedder sẵn có cho cột vector(1024): đệm 0 nếu nhỏ hơn 1024 chiều."""
    return inner if inner.dim == EMBED_DIM else PaddedEmbedder(inner, EMBED_DIM)


def make_embedder(settings: Any = None) -> Embedder:
    """Chọn embedder theo EMBEDDER: 'tei' (cần TEI_EMBED_URL), 'st' (bge-m3 trong tiến trình), còn lại
    HashingEmbedder đệm lên 1024. Không đặt EMBEDDER: dùng TEI nếu có TEI_EMBED_URL."""
    url = _cfg(settings, "TEI_EMBED_URL")
    kind = _cfg(settings, "EMBEDDER", "tei" if url else "hashing").lower()
    if kind == "st":
        from core.retrieval.local_models import SentenceTransformerEmbedder

        return pad_embedder(SentenceTransformerEmbedder())
    if url and kind == "tei":
        return TEIEmbedder(url, dim=EMBED_DIM)
    return PaddedEmbedder(HashingEmbedder(), EMBED_DIM)


async def _init_conn(con) -> None:
    from pgvector.asyncpg import register_vector

    await register_vector(con)


async def create_pool(settings_or_dsn: Any, **kw):
    import asyncpg

    kw.setdefault("min_size", 1)
    kw.setdefault("max_size", 10)
    return await asyncpg.create_pool(_dsn(settings_or_dsn), init=_init_conn, **kw)


def _uuid(v: str | uuid.UUID | None) -> uuid.UUID | None:
    return None if v is None else (v if isinstance(v, uuid.UUID) else uuid.UUID(str(v)))


def _md5(s: str) -> str:
    return hashlib.md5(s.encode("utf-8")).hexdigest()


def tokens_for(text: str) -> str:
    return " ".join(word_tokenize(text))


# ---------------------------------------------------------------- nạp Corpus -> Postgres
async def load_corpus_to_postgres(corpus: Corpus, settings_or_dsn: Any, *, org_id: str | uuid.UUID | None = None,
                                  embedder: Embedder | None = None, pool=None, reembed: bool = False,
                                  batch_size: int = 64) -> dict[str, int]:
    """Upsert văn bản, chunk, toàn văn Điều và cạnh graph. Chạy lại an toàn (idempotent).

    - Chunk/Điều của văn bản được nạp lại mà không còn trong corpus mới sẽ bị xóa.
    - Chỉ embed chunk mới hoặc có nội dung thay đổi (so md5 của embed_text), trừ khi reembed=True.
    - Cạnh graph chỉ nạp cho kho công khai (org_id None); cạnh có đích chưa xác định ("?...") bị bỏ qua.
    Trả về số dòng đã ghi theo từng bảng.
    """
    org = _uuid(org_id)
    embedder = embedder or make_embedder(None if isinstance(settings_or_dsn, str) else settings_or_dsn)
    own_pool = pool is None
    if own_pool:
        pool = await create_pool(settings_or_dsn, max_size=2)
    stats = {"documents": 0, "chunks": 0, "embedded": 0, "articles": 0, "edges": 0, "deleted_chunks": 0}
    try:
        async with pool.acquire() as con, con.transaction():
            await con.execute("SELECT set_config('app.bypass_rls', 'on', true)")
            doc_ids = list(corpus.docs)

            # 1. Văn bản
            await con.executemany(
                f"""INSERT INTO legal_documents (doc_id, org_id, title, doc_type, issuer, issued_date, effective_date,
                        expiry_date, status, legal_field, source_url, ocr, aliases, extra, updated_at)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14::jsonb, now())
                    ON CONFLICT (doc_id, {_ORG_KEY}) DO UPDATE SET
                        title=EXCLUDED.title, doc_type=EXCLUDED.doc_type, issuer=EXCLUDED.issuer,
                        issued_date=EXCLUDED.issued_date, effective_date=EXCLUDED.effective_date,
                        expiry_date=EXCLUDED.expiry_date, status=EXCLUDED.status, legal_field=EXCLUDED.legal_field,
                        source_url=EXCLUDED.source_url, ocr=EXCLUDED.ocr, aliases=EXCLUDED.aliases,
                        extra=EXCLUDED.extra, updated_at=now()""",
                [(d.doc_id, org, d.title, str(d.doc_type), d.issuer, d.issued_date, d.effective_date, d.expiry_date,
                  str(d.status), d.legal_field, d.source_url, d.ocr, list(d.aliases),
                  json.dumps(d.extra or {}, ensure_ascii=False, default=str)) for d in corpus.docs.values()],
            )
            stats["documents"] = len(doc_ids)

            # 2. Chunk: xóa chunk cũ không còn tồn tại của các văn bản được nạp lại.
            chunks = list(corpus.chunks.values())
            ids = [c.chunk_id for c in chunks]
            res = await con.execute(
                "DELETE FROM legal_chunks WHERE org_id IS NOT DISTINCT FROM $1 "
                "AND (doc_id = ANY($2::text[]) OR source_doc_id = ANY($2::text[])) AND chunk_id <> ALL($3::text[])",
                org, doc_ids, ids,
            )
            stats["deleted_chunks"] = int(res.split()[-1])

            existing: dict[str, str] = {}
            if not reembed:
                rows = await con.fetch(
                    "SELECT chunk_id, md5(breadcrumb || E'\\n' || text) AS h FROM legal_chunks "
                    "WHERE org_id IS NOT DISTINCT FROM $1 AND embedding IS NOT NULL AND chunk_id = ANY($2::text[])",
                    org, ids,
                )
                existing = {r["chunk_id"]: r["h"] for r in rows}
            need = [c for c in chunks if existing.get(c.chunk_id) != _md5(c.embed_text)]
            vectors: dict[str, np.ndarray] = {}
            for i in range(0, len(need), batch_size):
                part = need[i:i + batch_size]
                mat = await asyncio.to_thread(embedder.embed, [c.embed_text for c in part])
                if mat.shape[1] != EMBED_DIM:
                    raise ValueError(f"embedding {mat.shape[1]} chiều, cột cần {EMBED_DIM}")
                vectors.update({c.chunk_id: mat[j] for j, c in enumerate(part)})
            stats["embedded"] = len(vectors)

            await con.executemany(
                f"""INSERT INTO legal_chunks (chunk_id, org_id, provision_id, doc_id, dieu_id, text, breadcrumb, citation,
                        valid_from, valid_to, amended_by, source_doc_id, kind, legal_field, rank, ocr, tokens, embedding)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18)
                    ON CONFLICT (chunk_id, {_ORG_KEY}) DO UPDATE SET
                        provision_id=EXCLUDED.provision_id, doc_id=EXCLUDED.doc_id, dieu_id=EXCLUDED.dieu_id,
                        text=EXCLUDED.text, breadcrumb=EXCLUDED.breadcrumb, citation=EXCLUDED.citation,
                        valid_from=EXCLUDED.valid_from, valid_to=EXCLUDED.valid_to, amended_by=EXCLUDED.amended_by,
                        source_doc_id=EXCLUDED.source_doc_id, kind=EXCLUDED.kind, legal_field=EXCLUDED.legal_field,
                        rank=EXCLUDED.rank, ocr=EXCLUDED.ocr, tokens=EXCLUDED.tokens,
                        embedding=COALESCE(EXCLUDED.embedding, legal_chunks.embedding)""",
                [(c.chunk_id, org, c.provision_id, c.doc_id, c.dieu_id, c.text, c.breadcrumb, c.citation,
                  c.valid_from, c.valid_to, list(c.amended_by), c.source_doc_id, c.kind, c.legal_field, c.rank, c.ocr,
                  tokens_for(c.embed_text), vectors.get(c.chunk_id)) for c in chunks],
            )
            stats["chunks"] = len(chunks)

            # 3. Toàn văn Điều
            art_ids = list(corpus.articles)
            await con.execute(
                "DELETE FROM legal_articles WHERE org_id IS NOT DISTINCT FROM $1 "
                "AND split_part(dieu_id, ':', 1) = ANY($2::text[]) AND dieu_id <> ALL($3::text[])",
                org, doc_ids, art_ids,
            )
            await con.executemany(
                f"""INSERT INTO legal_articles (dieu_id, org_id, text) VALUES ($1,$2,$3)
                    ON CONFLICT (dieu_id, {_ORG_KEY}) DO UPDATE SET text=EXCLUDED.text""",
                [(k, org, v) for k, v in corpus.articles.items()],
            )
            stats["articles"] = len(art_ids)

            # 4. Cạnh graph (bảng chung, chỉ kho công khai)
            if org is None:
                edges = [e for e in dict.fromkeys(corpus.edges) if not e.dst.startswith("?")]
                sure = {(e.src, e.dst, e.type) for e in edges}
                # Cạnh chưa chắc chắn (uncertain = true) cũng lưu để duyệt tay ở trang quản trị (legal_edge_reviews).
                unsure = [e for e in dict.fromkeys(corpus.uncertain_edges)
                          if not e.dst.startswith("?") and (e.src, e.dst, e.type) not in sure]
                unsure = list({(e.src, e.dst, e.type): e for e in unsure}.values())
                keys = [f"{e.src}\x1f{e.dst}\x1f{e.type}" for e in edges + unsure]
                await con.execute(
                    "DELETE FROM legal_edges WHERE split_part(src, ':', 1) = ANY($1::text[]) "
                    "AND (src || chr(31) || dst || chr(31) || type) <> ALL($2::text[])",
                    doc_ids, keys,
                )
                await con.executemany(
                    """INSERT INTO legal_edges (src, dst, type, evidence, confidence, method, uncertain)
                       VALUES ($1,$2,$3,$4,$5,$6,$7)
                       ON CONFLICT (src, dst, type) DO UPDATE SET evidence=EXCLUDED.evidence,
                           confidence=EXCLUDED.confidence, method=EXCLUDED.method, uncertain=EXCLUDED.uncertain""",
                    [(e.src, e.dst, str(e.type), e.evidence, float(e.confidence), e.method, flag)
                     for flag, group in ((False, edges), (True, unsure)) for e in group],
                )
                if await con.fetchval("SELECT to_regclass('legal_edge_reviews') IS NOT NULL"):
                    await con.execute(
                        "UPDATE legal_edges e SET verified = r.verified FROM legal_edge_reviews r "
                        "WHERE e.src = r.src AND e.dst = r.dst AND e.type = r.type "
                        "AND e.verified IS DISTINCT FROM r.verified")
                stats["edges"] = len(edges)
                stats["uncertain_edges"] = len(unsure)
    finally:
        if own_pool:
            await pool.close()
    return stats


async def delete_documents(settings_or_dsn: Any, doc_ids: Sequence[str], *, org_id: str | uuid.UUID | None = None,
                           pool=None) -> int:
    """Xóa hẳn văn bản (và chunk, Điều, cạnh xuất phát từ nó) khỏi kho — dùng khi văn bản bị gỡ khỏi manifest."""
    if not doc_ids:
        return 0
    org = _uuid(org_id)
    own_pool = pool is None
    if own_pool:
        pool = await create_pool(settings_or_dsn, max_size=1)
    try:
        async with pool.acquire() as con, con.transaction():
            await con.execute("SELECT set_config('app.bypass_rls', 'on', true)")
            ids = list(doc_ids)
            await con.execute("DELETE FROM legal_chunks WHERE org_id IS NOT DISTINCT FROM $1 AND doc_id = ANY($2::text[])",
                              org, ids)
            await con.execute("DELETE FROM legal_articles WHERE org_id IS NOT DISTINCT FROM $1 "
                              "AND split_part(dieu_id, ':', 1) = ANY($2::text[])", org, ids)
            if org is None:
                await con.execute("DELETE FROM legal_edges WHERE split_part(src, ':', 1) = ANY($1::text[])", ids)
            res = await con.execute("DELETE FROM legal_documents WHERE org_id IS NOT DISTINCT FROM $1 "
                                    "AND doc_id = ANY($2::text[])", org, ids)
            return int(res.split()[-1])
    finally:
        if own_pool:
            await pool.close()


# ---------------------------------------------------------------- đọc Postgres -> Corpus
_CHUNK_COLS = ("chunk_id, provision_id, doc_id, dieu_id, text, breadcrumb, citation, valid_from, valid_to, "
               "amended_by, source_doc_id, kind, legal_field, rank, ocr")


def _json(v) -> dict:
    """jsonb đọc qua asyncpg là chuỗi (không đăng ký codec); DB chưa có cột extra -> {}."""
    if v is None:
        return {}
    return json.loads(v) if isinstance(v, str) else dict(v)


def _row_to_chunk(r) -> Chunk:
    return Chunk(
        chunk_id=r["chunk_id"], provision_id=r["provision_id"], doc_id=r["doc_id"], dieu_id=r["dieu_id"],
        text=r["text"], breadcrumb=r["breadcrumb"], citation=r["citation"], valid_from=r["valid_from"],
        valid_to=r["valid_to"], amended_by=list(r["amended_by"] or []), source_doc_id=r["source_doc_id"],
        kind=r["kind"], legal_field=r["legal_field"], rank=r["rank"], ocr=r["ocr"],
    )


def _row_to_edge(r) -> Edge:
    return Edge(r["src"], r["dst"], EdgeType(r["type"]), evidence=r["evidence"], confidence=float(r["confidence"]),
                method=r["method"])


async def load_corpus_from_postgres(pool, *, org_id: str | uuid.UUID | None = None) -> Corpus:
    """Dựng lại Corpus trong bộ nhớ (kho công khai, hoặc chỉ tài liệu của một tổ chức nếu có org_id)."""
    org = _uuid(org_id)
    c = Corpus()
    async with pool.acquire() as con, con.transaction():
        if org is not None:
            await con.execute("SELECT set_config('app.org_id', $1, true)", str(org))
        for r in await con.fetch("SELECT * FROM legal_documents WHERE org_id IS NOT DISTINCT FROM $1 ORDER BY doc_id",
                                 org):
            c.docs[r["doc_id"]] = Document(
                doc_id=r["doc_id"], title=r["title"], doc_type=DocType(r["doc_type"]), issuer=r["issuer"],
                issued_date=r["issued_date"], effective_date=r["effective_date"], expiry_date=r["expiry_date"],
                status=ValidityStatus(r["status"]), legal_field=r["legal_field"], source_url=r["source_url"],
                ocr=r["ocr"], aliases=list(r["aliases"] or []), extra=_json(r.get("extra")),
            )
        for r in await con.fetch(f"SELECT {_CHUNK_COLS} FROM legal_chunks WHERE org_id IS NOT DISTINCT FROM $1 "
                                 "ORDER BY chunk_id", org):
            c._put_chunk(_row_to_chunk(r))
        c.articles = {r["dieu_id"]: r["text"] for r in await con.fetch(
            "SELECT dieu_id, text FROM legal_articles WHERE org_id IS NOT DISTINCT FROM $1", org)}
        if org is None:
            rows = await con.fetch("SELECT * FROM legal_edges ORDER BY src, dst, type")
            # verified (duyệt tay): true -> dùng kể cả cạnh chưa chắc chắn; false -> bỏ.
            c.edges = [_row_to_edge(r) for r in rows
                       if r["verified"] is not False and (not r.get("uncertain") or r["verified"] is True)]
            c.uncertain_edges = [_row_to_edge(r) for r in rows if r.get("uncertain") and r["verified"] is None]
    c._index_edges()
    return c


# ---------------------------------------------------------------- tìm kiếm
class PgRetriever:
    """Cùng giao diện với HybridRetriever nhưng chạy trên Postgres (search là coroutine).

    - Từ khóa: full-text `tsv @@ query` xếp hạng bằng ts_rank_cd. Câu hỏi được tách từ như lúc nạp rồi
      nối các từ bằng OR (websearch_to_tsquery '... or ...'): plainto_tsquery ghép AND mọi từ nên câu hỏi
      tự nhiên dài gần như không khớp chunk nào.
    - Vector: pgvector cosine (`<=>`).
    - Lọc trong SQL: khoảng hiệu lực, lĩnh vực, danh sách văn bản, phạm vi tổ chức (công khai, hoặc
      công khai + một tổ chức). Hai danh sách được gộp bằng RRF.
    """

    def __init__(self, pool, embedder: Embedder | None = None, *, org_id: str | uuid.UUID | None = None):
        self.pool = pool
        self.embedder = embedder
        self.org_id = _uuid(org_id)
        self._iterative_scan: bool | None = None

    def for_org(self, org_id: str | uuid.UUID | None) -> PgRetriever:
        r = PgRetriever(self.pool, self.embedder, org_id=org_id)
        r._iterative_scan = self._iterative_scan
        return r

    @staticmethod
    def _where(start: int) -> str:
        a, f, d, o = (f"${start + i}" for i in range(4))
        return (f"(valid_from IS NULL OR valid_from <= {a}::date) AND (valid_to IS NULL OR {a}::date < valid_to) "
                f"AND ({f}::text = '' OR legal_field = '' OR legal_field = {f}::text) "
                f"AND (cardinality({d}::text[]) = 0 OR doc_id = ANY({d}::text[])) "
                f"AND (org_id IS NULL OR org_id = {o}::uuid)")

    def _filter_args(self, filters: SearchFilters) -> list:
        return [filters.as_of, filters.legal_field or "", list(filters.doc_ids), self.org_id]

    async def _setup(self, con) -> None:
        if self.org_id is not None:
            await con.execute("SELECT set_config('app.org_id', $1, true)", str(self.org_id))
        if self._iterative_scan is None:
            v = await con.fetchval("SELECT extversion FROM pg_extension WHERE extname = 'vector'") or "0"
            self._iterative_scan = tuple(int(x) for x in v.split(".")[:2]) >= (0, 8)
        if self._iterative_scan:
            # Lọc sau HNSW có thể làm hụt kết quả; quét lặp cho tới khi đủ k dòng thỏa bộ lọc.
            await con.execute("SELECT set_config('hnsw.iterative_scan', 'relaxed_order', true)")

    async def _bm25(self, con, query: str, filters: SearchFilters, k: int) -> list[ScoredChunk]:
        toks = list(dict.fromkeys(t for t in word_tokenize(query) if t and not t.startswith("-")))
        if not toks:
            return []
        q = " or ".join(t.replace('"', "") for t in toks)
        rows = await con.fetch(
            f"""SELECT {_CHUNK_COLS}, ts_rank_cd(tsv, q, 1) AS score
                FROM legal_chunks, websearch_to_tsquery('simple', $1) AS q
                WHERE tsv @@ q AND {self._where(2)}
                ORDER BY score DESC, chunk_id LIMIT $6""",
            q, *self._filter_args(filters), k,
        )
        return [ScoredChunk(_row_to_chunk(r), float(r["score"]), source="bm25") for r in rows]

    async def _dense(self, con, vec: np.ndarray, filters: SearchFilters, k: int) -> list[ScoredChunk]:
        rows = await con.fetch(
            f"""SELECT {_CHUNK_COLS}, 1 - (embedding <=> $1) AS score
                FROM legal_chunks
                WHERE embedding IS NOT NULL AND {self._where(2)}
                ORDER BY embedding <=> $1 LIMIT $6""",
            vec, *self._filter_args(filters), k,
        )
        return [ScoredChunk(_row_to_chunk(r), float(r["score"]), source="dense") for r in rows]

    async def search(self, queries: list[str], filters: SearchFilters, *, k_each: int = 30,
                     use_bm25: bool = True, use_dense: bool = True, limit: int = 50) -> list[ScoredChunk]:
        from core.telemetry import stage

        dense_on = use_dense and self.embedder is not None
        vecs = None
        if dense_on and queries:
            with stage("embed", queries=len(queries)):
                vecs = await asyncio.to_thread(self.embedder.embed, list(queries))
        lists: list[list[ScoredChunk]] = []
        async with self.pool.acquire() as con, con.transaction():
            await self._setup(con)
            for i, q in enumerate(queries):
                if use_bm25:
                    with stage("bm25", k=k_each):
                        lists.append(await self._bm25(con, q, filters, k_each))
                if vecs is not None:
                    with stage("dense", k=k_each):
                        lists.append(await self._dense(con, vecs[i], filters, k_each))
        lists = [lst for lst in lists if lst]
        if not lists:
            return []
        if len(lists) == 1:
            return lists[0][:limit]
        with stage("fusion", lists=len(lists)):
            return rrf(lists, limit=limit)


# ---------------------------------------------------------------- tài liệu riêng của tổ chức
def vector_literal(vec: np.ndarray) -> str:
    """Vector dạng văn bản pgvector ('[0.1,0.2,...]'), dùng với `$n::text::vector` trên kết nối chưa đăng ký codec."""
    return "[" + ",".join(f"{float(x):.7g}" for x in vec) + "]"


async def store_org_chunks(con, corpus: Corpus, vectors: np.ndarray, *, org_id: str | uuid.UUID) -> int:
    """Ghi chunk + embedding + toàn văn Điều của tài liệu riêng (đã có dòng legal_documents) trên kết nối của
    transaction đang mở (đã đặt app.org_id). Xóa chunk/Điều cũ của các văn bản đó trước: nạp lại không để sót
    chunk cũ. `vectors` theo thứ tự `corpus.chunks.values()`, đủ EMBED_DIM chiều."""
    org = _uuid(org_id)
    doc_ids = list(corpus.docs)
    chunks = list(corpus.chunks.values())
    if len(chunks) != len(vectors):
        raise ValueError("số vector khác số chunk")
    await delete_org_chunks(con, doc_ids, org_id=org)
    await con.executemany(
        """INSERT INTO legal_chunks (chunk_id, org_id, provision_id, doc_id, dieu_id, text, breadcrumb, citation,
               valid_from, valid_to, amended_by, source_doc_id, kind, legal_field, rank, ocr, tokens, embedding)
           VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18::text::vector)""",
        [(c.chunk_id, org, c.provision_id, c.doc_id, c.dieu_id, c.text, c.breadcrumb, c.citation, c.valid_from,
          c.valid_to, list(c.amended_by), c.source_doc_id, c.kind, c.legal_field, c.rank, c.ocr,
          tokens_for(c.embed_text), vector_literal(vectors[i])) for i, c in enumerate(chunks)],
    )
    await con.executemany("INSERT INTO legal_articles (dieu_id, org_id, text) VALUES ($1,$2,$3)",
                          [(k, org, v) for k, v in corpus.articles.items()])
    return len(chunks)


async def delete_org_chunks(con, doc_ids: Sequence[str], *, org_id: str | uuid.UUID) -> None:
    """Xóa chunk và toàn văn Điều của các tài liệu riêng (trong transaction đang mở)."""
    org = _uuid(org_id)
    ids = list(doc_ids)
    await con.execute("DELETE FROM legal_chunks WHERE org_id = $1 AND doc_id = ANY($2::text[])", org, ids)
    await con.execute("DELETE FROM legal_articles WHERE org_id = $1 AND split_part(dieu_id, ':', 1) = ANY($2::text[])",
                      org, ids)


async def load_org_corpus(con, org_id: str | uuid.UUID, *, approved_only: bool = True) -> Corpus:
    """Corpus (không có embedding) gồm tài liệu riêng của một tổ chức, trên kết nối của transaction đang mở."""
    org = _uuid(org_id)
    c = Corpus()
    cond = " AND review_status = 'approved'" if approved_only else ""
    for r in await con.fetch(f"SELECT doc_id, title FROM legal_documents WHERE org_id = $1{cond} ORDER BY updated_at",
                             org):
        c.docs[r["doc_id"]] = Document(doc_id=r["doc_id"], title=r["title"], doc_type=DocType.KHAC,
                                       status=ValidityStatus.CON_HIEU_LUC, legal_field="", source_url="")
    ids = list(c.docs)
    for r in await con.fetch(f"SELECT {_CHUNK_COLS} FROM legal_chunks WHERE org_id = $1 AND doc_id = ANY($2::text[]) "
                             "ORDER BY chunk_id", org, ids):
        c._put_chunk(_row_to_chunk(r))
    c.articles = {r["dieu_id"]: r["text"] for r in await con.fetch(
        "SELECT dieu_id, text FROM legal_articles WHERE org_id = $1 AND split_part(dieu_id, ':', 1) = ANY($2::text[])",
        org, ids)}
    c._index_edges()
    return c


class PgOrgRetriever:
    """Tìm trong tài liệu riêng (đã duyệt) của MỘT tổ chức: full-text + vector chính xác, gộp RRF.

    `tx`: hàm trả về async context manager mở transaction có ngữ cảnh tổ chức (apps.api.db.Database.tenant_tx), nên
    RLS chặn thêm một lớp ngoài điều kiện `org_id = ...`. Vector truyền dạng văn bản (kết nối không cần codec).
    Chunk của tổ chức được lọc trước (CTE MATERIALIZED) rồi mới xếp theo khoảng cách: chỉ mục HNSW chung với kho
    công khai sẽ bỏ sót chunk riêng nếu lọc sau.
    """

    def __init__(self, tx, org_id: str | uuid.UUID, embedder: Embedder | None):
        self.tx, self.org_id, self.embedder = tx, _uuid(org_id), embedder

    _SCOPE = ("org_id = $1 AND doc_id IN (SELECT doc_id FROM legal_documents d WHERE d.org_id = $1 "
              "AND d.review_status = 'approved') AND (valid_from IS NULL OR valid_from <= $2::date) "
              "AND (valid_to IS NULL OR $2::date < valid_to)")

    async def _bm25(self, con, query: str, filters: SearchFilters, k: int) -> list[ScoredChunk]:
        toks = list(dict.fromkeys(t for t in word_tokenize(query) if t and not t.startswith("-")))
        if not toks:
            return []
        q = " or ".join(t.replace('"', "") for t in toks)
        rows = await con.fetch(
            f"""SELECT {_CHUNK_COLS}, ts_rank_cd(tsv, q, 1) AS score
                FROM legal_chunks, websearch_to_tsquery('simple', $3) AS q
                WHERE tsv @@ q AND {self._SCOPE}
                ORDER BY score DESC, chunk_id LIMIT $4""",
            self.org_id, filters.as_of, q, k)
        return [ScoredChunk(_row_to_chunk(r), float(r["score"]), source="bm25") for r in rows]

    async def _dense(self, con, vec: np.ndarray, filters: SearchFilters, k: int) -> list[ScoredChunk]:
        rows = await con.fetch(
            f"""WITH c AS MATERIALIZED (
                    SELECT {_CHUNK_COLS}, embedding FROM legal_chunks WHERE embedding IS NOT NULL AND {self._SCOPE})
                SELECT {_CHUNK_COLS}, 1 - (embedding <=> $3::text::vector) AS score
                FROM c ORDER BY embedding <=> $3::text::vector, chunk_id LIMIT $4""",
            self.org_id, filters.as_of, vector_literal(vec), k)
        return [ScoredChunk(_row_to_chunk(r), float(r["score"]), source="dense") for r in rows]

    async def search(self, queries: list[str], filters: SearchFilters, *, k_each: int = 30,
                     use_bm25: bool = True, use_dense: bool = True, limit: int = 50) -> list[ScoredChunk]:
        vecs = None
        if use_dense and self.embedder is not None and queries:
            vecs = await asyncio.to_thread(self.embedder.embed, list(queries))
        lists: list[list[ScoredChunk]] = []
        async with self.tx(str(self.org_id)) as con:
            for i, q in enumerate(queries):
                if use_bm25:
                    lists.append(await self._bm25(con, q, filters, k_each))
                if vecs is not None:
                    lists.append(await self._dense(con, vecs[i], filters, k_each))
        lists = [lst for lst in lists if lst]
        if not lists:
            return []
        if len(lists) == 1:
            return lists[0][:limit]
        return rrf(lists, limit=limit)


# ---------------------------------------------------------------- graph
async def amendment_chain(pool, provision_id: str, *, types: Sequence[EdgeType] = AMEND_TYPES,
                          max_depth: int = 10, with_depth: bool = False) -> list[Edge] | list[tuple[Edge, int]]:
    """Mọi cạnh sửa đổi/thay thế/bãi bỏ tác động tới một điều khoản, theo bắc cầu (dùng cho "theo dõi văn bản").

    Một cạnh tác động tới nút X nếu đích của nó là X, là điều khoản con của X (sửa khoản 1 khi theo dõi
    cả Điều), hoặc là tổ tiên của X (thay thế cả văn bản). Từ mỗi điều khoản sửa đổi tìm tiếp các cạnh
    sửa đổi chính nó (văn bản sửa đổi bị sửa đổi tiếp), tối đa max_depth bước. Kết quả theo thứ tự độ sâu.
    Bản trong bộ nhớ (cùng ngữ nghĩa, cho kho từ file): core.graph.amendments.amendment_chain_memory.
    API: GET /corpus/amendments?provision_id=...
    """
    rows = await pool.fetch(
        """WITH RECURSIVE chain(src, dst, type, evidence, confidence, method, depth) AS (
               SELECT e.src, e.dst, e.type, e.evidence, e.confidence, e.method, 1
               FROM legal_edges e
               WHERE e.type = ANY($2::text[]) AND e.verified IS NOT FALSE AND (NOT e.uncertain OR e.verified)
                 AND (e.dst = $1 OR starts_with(e.dst, $1 || ':') OR starts_with($1, e.dst || ':'))
               UNION
               SELECT e.src, e.dst, e.type, e.evidence, e.confidence, e.method, c.depth + 1
               FROM legal_edges e JOIN chain c
                 ON e.dst = c.src OR starts_with(e.dst, c.src || ':') OR starts_with(c.src, e.dst || ':')
               WHERE e.type = ANY($2::text[]) AND e.verified IS NOT FALSE AND (NOT e.uncertain OR e.verified)
                 AND c.depth < $3
           )
           SELECT src, dst, type, min(evidence) AS evidence, max(confidence) AS confidence,
                  min(method) AS method, min(depth) AS depth
           FROM chain GROUP BY src, dst, type ORDER BY min(depth), src, dst""",
        provision_id, [str(t) for t in types], max_depth,
    )
    if with_depth:
        return [(_row_to_edge(r), int(r["depth"])) for r in rows]
    return [_row_to_edge(r) for r in rows]


__all__ = [
    "EMBED_DIM",
    "PaddedEmbedder",
    "PgOrgRetriever",
    "PgRetriever",
    "amendment_chain",
    "create_pool",
    "delete_documents",
    "delete_org_chunks",
    "load_corpus_from_postgres",
    "load_corpus_to_postgres",
    "load_org_corpus",
    "make_embedder",
    "pad_embedder",
    "store_org_chunks",
    "tokens_for",
    "vector_literal",
]
