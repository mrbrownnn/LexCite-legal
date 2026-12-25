"""Cấu hình LLM / canary đi qua Settings (A5, C8)."""
import pytest

from apps.api.settings import Settings
from core.llm import AnthropicLLM, FailoverLLM, build_llm_from_env
from core.llm_offline import OfflineLLM
from core.security import canary, harden_system, set_canary


def test_prompt_canary_required_in_prod():
    with pytest.raises(RuntimeError, match="PROMPT_CANARY"):
        Settings(ENV="prod", PROMPT_CANARY="", _env_file=None).check_runtime()
    with pytest.raises(RuntimeError):
        Settings(ENV="prod", PROMPT_CANARY="short", _env_file=None).check_runtime()
    Settings(ENV="prod", PROMPT_CANARY="x" * 32, RERANKER="tei", BILLING_PROVIDER="stripe", EINVOICE_PROVIDER="none",
             _env_file=None).check_runtime()
    Settings(ENV="dev", PROMPT_CANARY="", _env_file=None).check_runtime()


@pytest.mark.parametrize(("billing", "einvoice", "error"), [
    ("mock", "none", "BILLING_PROVIDER"),
    ("stripe", "mock", "EINVOICE_PROVIDER"),
])
def test_prod_rejects_mock_providers(billing, einvoice, error):
    from apps.api.main import create_app

    settings = Settings(ENV="prod", PROMPT_CANARY="x" * 32, RERANKER="tei", BILLING_PROVIDER=billing, EINVOICE_PROVIDER=einvoice,
                        _env_file=None)
    with pytest.raises(RuntimeError, match=error):
        settings.check_runtime()
    with pytest.raises(RuntimeError, match=error):
        create_app(settings)


@pytest.mark.parametrize(("billing", "einvoice", "error"), [
    ("mock", "none", "BILLING_PROVIDER"),
    ("stripe", "mock", "EINVOICE_PROVIDER"),
])
async def test_prod_billing_job_rejects_mock_providers(monkeypatch, billing, einvoice, error):
    from apps.api import jobs

    settings = Settings(ENV="prod", PROMPT_CANARY="x" * 32, RERANKER="tei", BILLING_PROVIDER=billing, EINVOICE_PROVIDER=einvoice,
                        _env_file=None)
    monkeypatch.setattr(jobs, "get_settings", lambda: settings)
    with pytest.raises(RuntimeError, match=error):
        await jobs._main("billing")


@pytest.mark.parametrize("einvoice", ["sepay", "none"])
def test_prod_allows_non_mock_providers(einvoice):
    Settings(ENV="prod", PROMPT_CANARY="x" * 32, RERANKER="tei", BILLING_PROVIDER="stripe", EINVOICE_PROVIDER=einvoice,
             STRIPE_SECRET_KEY="", STRIPE_PRICE_PRO="", _env_file=None).check_runtime()


def test_prod_rejects_lexical_reranker():
    settings = Settings(ENV="prod", PROMPT_CANARY="x" * 32, BILLING_PROVIDER="stripe", EINVOICE_PROVIDER="none",
                        RERANKER="lexical", _env_file=None)
    with pytest.raises(RuntimeError, match="RERANKER"):
        settings.check_runtime()


@pytest.mark.parametrize("env", ["dev", "test", "staging"])
def test_non_prod_allows_mock_providers(env):
    Settings(ENV=env, BILLING_PROVIDER="mock", EINVOICE_PROVIDER="mock", _env_file=None).check_runtime()


def test_canary_is_random_by_default_and_configurable():
    before = canary()
    assert before.startswith("cnr-") and before != "cnr-" + "0" * 16
    try:
        assert set_canary("") == before                 # seed rỗng: giữ nguyên
        new = set_canary("a-very-secret-seed-value")
        assert new != before and canary() == new and new in harden_system("SYS", "en")
        assert set_canary("a-very-secret-seed-value") == new   # ổn định theo seed (mọi replica giống nhau)
    finally:
        import core.security.hardening as h
        h._canary = before


def test_llm_env_from_settings(monkeypatch):
    monkeypatch.setenv("LLM_EFFORT", "max")             # env thô bị bỏ qua khi API truyền cấu hình từ Settings
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    s = Settings(LLM_PROVIDER="anthropic", LLM_EFFORT="medium", LLM_SECONDARY="offline", _env_file=None)
    llm = build_llm_from_env(s.llm_env())
    assert isinstance(llm, FailoverLLM) and isinstance(llm.secondary, OfflineLLM)
    assert isinstance(llm.primary, AnthropicLLM) and llm.primary.effort == "medium"

    s = Settings(LLM_PROVIDER="openai", OPENAI_SMALL_MODEL="gpt-x", OPENAI_REASONING_EFFORT="high", _env_file=None)
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    llm = build_llm_from_env(s.llm_env())
    assert llm.small_model == "gpt-x" and llm.effort == "high"

    assert isinstance(build_llm_from_env(Settings(LLM_PROVIDER="offline", _env_file=None).llm_env()), OfflineLLM)


def test_postgres_corpus_requires_neo4j():
    """Postgres không lưu cạnh: kho Postgres mà không có Neo4j thì mất toàn bộ graph."""
    from apps.api.main import create_app

    bad = Settings(ENV="dev", CORPUS_SOURCE="postgres", GRAPH_STORE="memory", _env_file=None)
    with pytest.raises(RuntimeError, match="GRAPH_STORE=neo4j"):
        bad.check_runtime()
    with pytest.raises(RuntimeError, match="GRAPH_STORE=neo4j"):
        create_app(bad)
    Settings(ENV="dev", CORPUS_SOURCE="postgres", GRAPH_STORE="neo4j", _env_file=None).check_runtime()
    Settings(ENV="dev", CORPUS_SOURCE="file", GRAPH_STORE="memory", _env_file=None).check_runtime()


@pytest.mark.parametrize("password", [None, "", "legalgraph", "neo4j"])
def test_prod_rejects_default_neo4j_password(monkeypatch, password):
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    base = {"PROMPT_CANARY": "x" * 32, "RERANKER": "tei", "BILLING_PROVIDER": "stripe",
            "EINVOICE_PROVIDER": "none", "CORPUS_SOURCE": "postgres", "GRAPH_STORE": "neo4j",
            "_env_file": None}
    chosen = {} if password is None else {"NEO4J_PASSWORD": password}
    with pytest.raises(RuntimeError, match="NEO4J_PASSWORD"):
        Settings(ENV="prod", **base, **chosen).check_runtime()
    Settings(ENV="dev", **base, **chosen).check_runtime()  # dev dùng được mật khẩu mặc định của compose
    Settings(ENV="prod", **base, NEO4J_PASSWORD="mat-khau-rieng-dai").check_runtime()


def test_migrate_refuses_invalid_config_before_touching_schema(monkeypatch):
    """Thiếu Neo4j thì dừng trước migration: 014 xóa bảng cạnh mà bản cũ còn đọc."""
    from apps.api import migrate as m

    called = []
    monkeypatch.setattr(m, "get_settings", lambda: Settings(_env_file=None, CORPUS_SOURCE="postgres",
                                                            GRAPH_STORE="memory"))
    monkeypatch.setattr(m, "migrate", lambda dsn: called.append(dsn))
    with pytest.raises(RuntimeError, match="GRAPH_STORE"):
        m.main()
    assert not called
