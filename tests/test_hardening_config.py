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
    Settings(ENV="prod", PROMPT_CANARY="x" * 32, _env_file=None).check_runtime()
    Settings(ENV="dev", PROMPT_CANARY="", _env_file=None).check_runtime()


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
