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
    # Số liệu trang quản trị đến từ dữ liệu mẫu (seed): hiện nhãn "Demo data". Để trống = bật khi ENV=dev.
    DEMO_DATA: bool | None = None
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
    # neo4j: cạnh pháp lý đọc từ Neo4j (compose, production) | memory: cạnh trong corpus JSON (test, eval, chạy lẻ)
    GRAPH_STORE: Literal["memory", "neo4j"] = "memory"
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "legalgraph"
    NEO4J_DATABASE: str = "neo4j"
    EMBEDDER: Literal["hashing", "tei", "st"] = "hashing"
    TEI_EMBED_URL: str = "http://localhost:8080"
    RERANKER: Literal["lexical", "tei", "st"] = "lexical"
    # Semantic cache: "postgres" dùng chung giữa các replica (bảng semantic_cache), "memory" chỉ một tiến trình.
    SEMANTIC_CACHE: Literal["postgres", "memory", "off"] = "postgres"
    TEI_RERANK_URL: str = "http://localhost:8081"
    LLM_PROVIDER: Literal["anthropic", "openai", "offline", ""] = ""
    ANTHROPIC_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    LLM_SMALL_MODEL: str = "claude-haiku-5-5"
    LLM_FALLBACK_MODEL: str = "claude-sonnet-5-5"
    LLM_EFFORT: str = "low"                # low | medium | high | xhigh | max
    # LLM_PROVIDER=openai: model chính / dự phòng / mức suy luận
    OPENAI_SMALL_MODEL: str = "gpt-5.4-mini"
    OPENAI_FALLBACK_MODEL: str = "gpt-5.5"
    OPENAI_REASONING_EFFORT: str = "low"
    # Nhà cung cấp dự phòng khi nhà cung cấp chính sự cố (core.llm.FailoverLLM)
    LLM_SECONDARY: Literal["none", "offline", "anthropic_alt"] = "none"
    LLM_SECONDARY_BEDROCK_REGION: str = ""
    LLM_SECONDARY_MODEL_PREFIX: str = "anthropic."
    LLM_SECONDARY_BASE_URL: str = ""
    LLM_SECONDARY_API_KEY: str = ""
    LLM_SECONDARY_SERVER_FALLBACK: bool = True
    # Bí mật sinh canary trong system prompt (phát hiện lộ prompt). Bắt buộc khi ENV=prod; để trống ở dev:
    # mỗi tiến trình tự sinh ngẫu nhiên.
    PROMPT_CANARY: str = ""
    # Trần chi phí LLM toàn hệ thống mỗi ngày (USD), áp dụng cho mọi đường (chat, API công khai, khách).
    LLM_DAILY_COST_CAP_USD: float = 50.0
    # Khi chạm trần: "retrieval_only" = chỉ trả nguồn tra cứu (không sinh câu trả lời), "reject" = từ chối (503).
    # API công khai luôn trả 503.
    LLM_COST_CAP_MODE: Literal["retrieval_only", "reject"] = "retrieval_only"
    # Để trống: 0.15 với reranker lexical (thang điểm khác), RAGConfig.min_rerank_score với bge-reranker (tei/st)
    # — hiệu chỉnh trên bộ đánh giá thật, xem eval/results/real_models.md và eval/thresholds_real.json.
    MIN_RERANK_SCORE: float | None = None

    @property
    def min_rerank_score(self) -> float:
        if self.MIN_RERANK_SCORE is not None:
            return self.MIN_RERANK_SCORE
        if self.RERANKER == "lexical":
            return 0.15
        from core.pipeline import RAGConfig  # một nguồn duy nhất cho ngưỡng bge-reranker (tei/st)

        return RAGConfig().min_rerank_score

    # Kéo khoản định nghĩa (cạnh DINH_NGHIA) khi câu hỏi nhắc thuật ngữ của văn bản đã tìm thấy.
    USE_DEFINITIONS: bool | None = None

    BILLING_PROVIDER: Literal["mock", "stripe"] = "mock"
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    STRIPE_PRICE_PRO: str = ""
    BILLING_GRACE_DAYS: int = 5

    # ---------- Thanh toán trong nước, kỳ trả trước 1/3/12 tháng — docs/operations.md "Thanh toán Việt Nam"
    # PayOS (VietQR): https://payos.vn/docs/api/ — khóa lấy ở my.payos.vn > Kênh thanh toán.
    PAYOS_CLIENT_ID: str = ""
    PAYOS_API_KEY: str = ""
    PAYOS_CHECKSUM_KEY: str = ""
    PAYOS_API_URL: str = "https://api-merchant.payos.vn"
    # VNPay: https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html — mặc định là URL sandbox.
    VNPAY_TMN_CODE: str = ""
    VNPAY_HASH_SECRET: str = ""
    VNPAY_URL: str = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
    VNPAY_API_URL: str = "https://sandbox.vnpayment.vn/merchant_webapi/api/transaction"
    PAYMENT_ORDER_TTL_MINUTES: int = 15        # hạn của link/QR thanh toán
    PAYMENT_EXPIRE_AFTER_MINUTES: int = 60     # quá hạn chừng này mà cổng vẫn báo chờ -> đóng đơn
    BILLING_PREPAID_GRACE_DAYS: int = 3        # ân hạn sau ngày hết kỳ trả trước, rồi hạ về Free

    # ---------- Hóa đơn điện tử (Nghị định 123/2020/NĐ-CP) — apps/api/billing/einvoice.py
    EINVOICE_PROVIDER: Literal["mock", "sepay", "none"] = "mock"
    SEPAY_EINVOICE_URL: str = "https://einvoice-api-sandbox.sepay.vn"
    SEPAY_EINVOICE_CLIENT_ID: str = ""
    SEPAY_EINVOICE_CLIENT_SECRET: str = ""
    SEPAY_EINVOICE_PROVIDER_ACCOUNT_ID: str = ""
    SEPAY_EINVOICE_TEMPLATE_CODE: str = ""     # để trống: lấy từ GET /v1/provider-accounts/{id}
    SEPAY_EINVOICE_SERIES: str = ""            # để trống: lấy theo năm hiện tại (C{YY}...) từ API
    EINVOICE_MAX_ATTEMPTS: int = 8
    # Thuế suất GTGT ghi trên hóa đơn; giá trong plan_periods là giá cuối (đã gồm thuế nếu có).
    # KCT = không chịu thuế, KKKNT = không kê khai tính nộp thuế, hoặc 0/5/8/10 (%).
    # Căn cứ: Luật Thuế GTGT số 48/2024/QH15 (hiệu lực 01/7/2025; văn bản hợp nhất 12/VBHN-VPQH năm 2026):
    #   Điều 5 liệt kê "sản phẩm phần mềm, dịch vụ phần mềm" là đối tượng không chịu thuế -> mặc định KCT;
    #   Điều 9: thuế suất phổ thông 10%. https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/02/12-vbhn-vpqh.pdf
    # Việc dịch vụ hỏi đáp AI có thuộc "dịch vụ phần mềm" hay không phải do kế toán/tư vấn thuế xác nhận
    # trước khi go-live (docs/operations.md, checklist go-live).
    EINVOICE_VAT_RATE: Literal["KCT", "KKKNT", "0", "5", "8", "10"] = "KCT"

    EMAIL_PROVIDER: Literal["console", "resend"] = "console"
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = "Hỏi Luật <no-reply@example.com>"
    # Hộp thư nhận yêu cầu tư vấn gói Business (để trống = chỉ lưu vào DB, không gửi email)
    SALES_EMAIL: str = ""
    SALES_LEADS_PER_HOUR: int = 5

    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""

    ADMIN_REQUIRE_2FA: bool = True
    # Sentry (apps/api/sentry.py): để trống DSN = tắt. Môi trường mặc định lấy ENV.
    SENTRY_DSN: str = ""
    SENTRY_ENVIRONMENT: str = ""
    SENTRY_RELEASE: str = ""
    SENTRY_TRACES_SAMPLE_RATE: float = Field(default=0.05, ge=0.0, le=1.0)

    # Quan sát (docs/operations.md mục 6). OTLP chỉ bật khi có endpoint; TRACE_CONTENT chỉ dùng ở dev.
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""
    TRACE_CONTENT: bool = False
    METRICS_TOKEN: str = ""             # để trống: /metrics chỉ mở cho địa chỉ nội bộ
    LOG_FORMAT: Literal["json", "text", ""] = ""
    LOG_LEVEL: str = "INFO"
    RAG_TRACE_SAMPLE_RATE: float = Field(default=0.1, ge=0.0, le=1.0)
    RAG_TRACE_RETENTION_DAYS: int = 30
    WEB_EVENT_RETENTION_DAYS: int = 180   # sự kiện ẩn danh trang công khai (web_events)
    MAX_UPLOAD_MB: int = 10
    MAX_QUESTION_CHARS: int = 2000

    # ---------- Giới hạn tốc độ theo IP (khách chưa đăng nhập) — docs/operations.md "Giới hạn tốc độ"
    # Proxy tin cậy (CIDR): chỉ đọc X-Forwarded-For khi kết nối đến từ đây. Mặc định: loopback + mạng nội bộ
    # (reverse proxy / web Next.js trong cùng mạng docker).
    TRUSTED_PROXIES: Annotated[list[str], NoDecode] = Field(default_factory=lambda: [
        "127.0.0.1/32", "::1/128", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7"])
    IP_RATE_LIMIT_ENABLED: bool = True
    # Nhân mọi giới hạn theo IP (dev/CI chạy hàng trăm request từ một IP: đặt 20-50)
    IP_RATE_LIMIT_SCALE: float = 1.0
    RL_AUTH_PER_MIN: int = 20            # đăng nhập, refresh, quên/đặt lại mật khẩu, xác minh email, OAuth
    RL_REGISTER_PER_HOUR: int = 10       # đăng ký mỗi IP
    RL_REGISTER_DOMAIN_PER_HOUR: int = 30  # đăng ký mỗi tên miền email (trừ REGISTER_DOMAIN_EXEMPT)
    REGISTER_DOMAIN_EXEMPT: Annotated[list[str], NoDecode] = Field(default_factory=lambda: [
        "gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "live.com"])
    RL_PUBLIC_PER_MIN: int = 120         # đọc công khai: bảng giá, link chia sẻ, corpus, trạng thái
    RL_SALES_PER_MIN: int = 5            # form liên hệ (ngoài SALES_LEADS_PER_HOUR)
    RL_GUEST_PER_MIN: int = 30           # mọi endpoint dùng thử
    RL_ANON_PER_MIN: int = 60            # request không token còn lại
    RL_WEBHOOK_PER_MIN: int = 300        # webhook/IPN của cổng thanh toán (dồn dập khi cổng gọi lại)
    RL_AUTHED_IP_PER_MIN: int = 600      # trần thô theo IP cho request có token (chặn spam token giả)
    SSE_MAX_CONCURRENT_PER_IP: int = 4   # số luồng trả lời (SSE) đồng thời mỗi IP
    # Câu trả lời dùng model dự phòng (lớn) tốn thêm chừng này lượt trong bucket theo người dùng/tổ chức
    FALLBACK_COST_WEIGHT: int = 5

    # ---------- Chống bot khi đăng ký: thử thách ký HMAC (GET /auth/challenge) + trường bẫy "website"
    REGISTER_CHALLENGE_REQUIRED: bool = True
    REGISTER_CHALLENGE_MIN_SECONDS: float = 1.0
    REGISTER_CHALLENGE_MAX_SECONDS: int = 3600
    # Bí mật ký thử thách / token khách. Để trống = dẫn xuất từ khóa JWT (mọi replica dùng chung thư mục khóa)
    APP_SECRET: str = ""

    # ---------- Dùng thử không cần đăng ký và tài khoản chưa xác minh email: chỉ lưu Redis
    GUEST_ENABLED: bool = True
    GUEST_QUESTIONS_PER_DAY: int = 3     # mỗi IP và mỗi token khách
    GUEST_TOKEN_TTL_SECONDS: int = 86400
    UNVERIFIED_EPHEMERAL: bool = True    # chưa xác minh email: hội thoại/tin nhắn/usage chỉ ở Redis
    EPHEMERAL_TTL_SECONDS: int = 86400
    EPHEMERAL_MAX_CONVERSATIONS: int = 10
    EPHEMERAL_MAX_MESSAGES: int = 60     # mỗi hội thoại
    EPHEMERAL_MAX_BYTES: int = 512_000   # mỗi hội thoại (JSON)

    # ---------- Ghi trễ (write-behind) usage_events / audit qua Redis stream
    WRITE_BEHIND_ENABLED: bool = True
    WRITE_BEHIND_STREAM: str = "wb:events"
    WRITE_BEHIND_BATCH: int = 200
    WRITE_BEHIND_INTERVAL_MS: int = 1000
    WRITE_BEHIND_RECLAIM_MS: int = 30_000

    # ---------- Cache đọc công khai (LRU trong tiến trình + Redis)
    CACHE_LOCAL_MAX: int = 2048
    CACHE_TTL_SECONDS: int = 60

    @field_validator("TRUSTED_PROXIES", "REGISTER_DOMAIN_EXEMPT", mode="before")
    @classmethod
    def _split_list(cls, v):
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    def ip_limit(self, value: int) -> int:
        return max(1, round(value * self.IP_RATE_LIMIT_SCALE))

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
        if self.ANTHROPIC_API_KEY or os.getenv("ANTHROPIC_API_KEY"):
            return "anthropic"
        return "openai" if (self.OPENAI_API_KEY or os.getenv("OPENAI_API_KEY")) else "offline"

    def llm_env(self) -> dict[str, str]:
        """Cấu hình cho core.llm.build_llm_from_env."""
        return {
            "LLM_PROVIDER": self.llm_provider, "LLM_SMALL_MODEL": self.LLM_SMALL_MODEL,
            "LLM_FALLBACK_MODEL": self.LLM_FALLBACK_MODEL, "LLM_EFFORT": self.LLM_EFFORT,
            "OPENAI_SMALL_MODEL": self.OPENAI_SMALL_MODEL, "OPENAI_FALLBACK_MODEL": self.OPENAI_FALLBACK_MODEL,
            "OPENAI_REASONING_EFFORT": self.OPENAI_REASONING_EFFORT, "LLM_SECONDARY": self.LLM_SECONDARY,
            "LLM_SECONDARY_BEDROCK_REGION": self.LLM_SECONDARY_BEDROCK_REGION,
            "LLM_SECONDARY_MODEL_PREFIX": self.LLM_SECONDARY_MODEL_PREFIX,
            "LLM_SECONDARY_BASE_URL": self.LLM_SECONDARY_BASE_URL,
            "LLM_SECONDARY_API_KEY": self.LLM_SECONDARY_API_KEY,
            "LLM_SECONDARY_SERVER_FALLBACK": "1" if self.LLM_SECONDARY_SERVER_FALLBACK else "0",
        }

    def check_runtime(self) -> None:
        """Kiểm tra cấu hình bắt buộc lúc khởi động API và job. Sai thì dừng hẳn thay vì chạy thiếu an toàn."""
        if self.is_prod and len(self.PROMPT_CANARY) < 16:
            raise RuntimeError("PROMPT_CANARY phải được đặt (>= 16 ký tự ngẫu nhiên) khi ENV=prod")
        if self.is_prod and self.BILLING_PROVIDER == "mock":
            raise RuntimeError("BILLING_PROVIDER=mock không được phép khi ENV=prod; đặt BILLING_PROVIDER=stripe")
        if self.is_prod and self.EINVOICE_PROVIDER == "mock":
            raise RuntimeError("EINVOICE_PROVIDER=mock không được phép khi ENV=prod; đặt sepay hoặc none")
        if self.is_prod and self.RERANKER == "lexical":
            # Reranker lexical không so được câu trả lời tiếng Anh với luật tiếng Việt: verify sẽ bỏ qua điểm hỗ trợ.
            raise RuntimeError("RERANKER=lexical không được phép khi ENV=prod; đặt RERANKER=tei hoặc st")
        if self.CORPUS_SOURCE == "postgres" and self.GRAPH_STORE != "neo4j":
            # Postgres không lưu cạnh: thiếu Neo4j thì mất dẫn chiếu, hướng dẫn và ghi chú điều chỉnh mức tiền.
            raise RuntimeError("CORPUS_SOURCE=postgres cần GRAPH_STORE=neo4j")
        if self.is_prod and self.GRAPH_STORE == "neo4j" and self.NEO4J_PASSWORD in ("", "legalgraph", "neo4j"):
            raise RuntimeError("NEO4J_PASSWORD phải được đặt riêng khi ENV=prod")

    @property
    def log_format(self) -> str:
        return self.LOG_FORMAT or ("text" if self.ENV in ("dev", "test") else "json")

    @property
    def demo_data(self) -> bool:
        return self.DEMO_DATA if self.DEMO_DATA is not None else self.ENV == "dev"

    @property
    def is_prod(self) -> bool:
        return self.ENV == "prod"

    @property
    def google_enabled(self) -> bool:
        return bool(self.GOOGLE_CLIENT_ID and self.GOOGLE_CLIENT_SECRET)


@lru_cache
def get_settings() -> Settings:
    return Settings()
