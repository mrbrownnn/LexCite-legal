"""Ngưỡng từ chối mặc định của API theo RAGConfig (hiệu chỉnh ở eval/thresholds_real.json)."""


def test_api_threshold_defaults_follow_rag_config():
    from apps.api.settings import Settings
    from core.pipeline import RAGConfig

    for reranker in ("st", "tei"):
        assert Settings(_env_file=None, RERANKER=reranker).min_rerank_score == RAGConfig().min_rerank_score
    assert Settings(_env_file=None, RERANKER="lexical").min_rerank_score == 0.15
    assert Settings(_env_file=None, RERANKER="st", MIN_RERANK_SCORE=0.7).min_rerank_score == 0.7
