"""Lưu trữ Postgres (pgvector + full-text) cho kho văn bản pháp luật."""
from core.store.postgres import (
    EMBED_DIM,
    PgRetriever,
    amendment_chain,
    create_pool,
    load_corpus_from_postgres,
    load_corpus_to_postgres,
    make_embedder,
)

__all__ = [
    "EMBED_DIM", "PgRetriever", "amendment_chain", "create_pool", "load_corpus_from_postgres",
    "load_corpus_to_postgres", "make_embedder",
]
