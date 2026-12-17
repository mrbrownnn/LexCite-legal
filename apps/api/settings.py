"""Cấu hình đọc từ biến môi trường (pydantic-settings). Tên biến khớp với .env.example."""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True,
                                      case_sensitive=False)

    ENV: Literal["dev", "staging", "prod", "test"] = "dev"
    DATABASE_URL: str = "postgresql://legal:legal@localhost:5432/legal"
    REDIS_URL: str = "redis://localhost:6379/0"
    WEB_URL: str = "http://localhost:3000"
    API_URL: str = "http://localhost:8000"
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:3000"])
    COOKIE_SECURE: bool = False

    JWT_KEYS_DIR: str = "./keys"
    JWT_ISSUER: str = "legal-api"
    JWT_AUDIENCE: str = "legal-web"
    ACCESS_TOKEN_TTL_SECONDS: int = 900
    REFRESH_TOKEN_TTL_DAYS: int = 30
    REFRESH_REUSE_GRACE_SECONDS: int = 30

    CORPUS_PATH: str = "data/corpus.json"
    CORPUS_SOURCE: Literal["file", "postgres"] = "file"
    RETRIEVER: Literal["memory", "postgres"] = "memory"
    EMBEDDER: Literal["hashing", "tei", "st"] = "hashing"
    TEI_EMBED_URL: str = "http://localhost:8080"
    RERANKER: Literal["lexical", "tei", "st"] = "lexical"
    TEI_RERANK_URL: str = "http://localhost:8081"
    LLM_PROVIDER: Literal["anthropic", "offline", ""] = ""
    ANTHROPIC_API_KEY: str = ""
    LLM_SMALL_MODEL: str = "claude-haiku-5-5"
    LLM_FALLBACK_MODEL: str = "claude-sonnet-5-5"
    LLM_DAILY_COST_CAP_USD: float = 50.0
    # Để trống: 0.15 với reranker lexical (thang điểm khác), 0.5 với bge-reranker (tei/st) — hiệu chỉnh trên
    # bộ đánh giá thật, xem eval/results/real_models.md và eval/thresholds_real.json.
    MIN_RERANK_SCORE: float | None = None

    @property
    def min_rerank_score(self) -> float:
        if self.MIN_RERANK_SCORE is not None:
            return self.MIN_RERANK_SCORE
        return 0.15 if self.RERANKER == "lexical" else 0.5

    BILLING_PROVIDER: Literal["mock", "stripe"] = "mock"
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    STRIPE_PRICE_PRO: str = ""
    BILLING_GRACE_DAYS: int = 5

    EMAIL_PROVIDER: Literal["console", "resend"] = "console"
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = "Hỏi Luật <no-reply@example.com>"
    # Hộp thư nhận yêu cầu tư vấn gói Business (để trống = chỉ lưu vào DB, không gửi email)
    SALES_EMAIL: str = ""
    SALES_LEADS_PER_HOUR: int = 5

    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""

    ADMIN_REQUIRE_2FA: bool = True
    SENTRY_DSN: str = ""

    # Quan sát (docs/operations.md mục 6). OTLP chỉ bật khi có endpoint; TRACE_CONTENT chỉ dùng ở dev.
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""
    TRACE_CONTENT: bool = False
    METRICS_TOKEN: str = ""             # để trống: /metrics chỉ mở cho địa chỉ nội bộ
    LOG_FORMAT: Literal["json", "text", ""] = ""
    LOG_LEVEL: str = "INFO"
    RAG_TRACE_SAMPLE_RATE: float = Field(default=0.1, ge=0.0, le=1.0)
    RAG_TRACE_RETENTION_DAYS: int = 30
    MAX_UPLOAD_MB: int = 10
    MAX_QUESTION_CHARS: int = 2000

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, v):
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @property
    def llm_provider(self) -> str:
        if self.LLM_PROVIDER:
            return self.LLM_PROVIDER
        return "anthropic" if (self.ANTHROPIC_API_KEY or os.getenv("ANTHROPIC_API_KEY")) else "offline"

    @property
    def log_format(self) -> str:
        return self.LOG_FORMAT or ("text" if self.ENV in ("dev", "test") else "json")

    @property
    def is_prod(self) -> bool:
        return self.ENV == "prod"

    @property
    def google_enabled(self) -> bool:
        return bool(self.GOOGLE_CLIENT_ID and self.GOOGLE_CLIENT_SECRET)


@lru_cache
def get_settings() -> Settings:
    return Settings()
