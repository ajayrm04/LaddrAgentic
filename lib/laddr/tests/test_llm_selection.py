"""Tests for the dashboard per-run LLM provider/model selection."""

from __future__ import annotations

import asyncio

import pytest

from laddr.core.agent_runtime import Agent
from laddr.core.config import AgentConfig
from laddr.core.llm_catalog import (
    catalog,
    selection_payload,
    server_default,
    validate_selection,
)


# --------------------------------------------------------------------------- #
# Catalogue / validation
# --------------------------------------------------------------------------- #
def test_catalog_uses_environment_for_configured_flag(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    providers = {p["id"]: p for p in catalog()}
    assert providers["gemini"]["configured"] is True
    assert providers["groq"]["configured"] is False
    assert providers["gemini"]["default_model"] == "gemini-2.5-flash"
    assert providers["groq"]["default_model"] == "qwen/qwen3.8-27b"


def test_catalog_reads_keys_from_config_object():
    class FakeConfig:
        gemini_api_key = "from-file"
        groq_api_key = None
        openai_api_key = ""
        openrouter_api_key = "sk-or"

    providers = {p["id"]: p for p in catalog(config=FakeConfig())}
    assert providers["gemini"]["configured"] is True
    assert providers["groq"]["configured"] is False
    assert providers["openai"]["configured"] is False
    assert providers["openrouter"]["configured"] is True


def test_catalog_swaps_openai_models_for_openrouter_gateway():
    providers = {
        p["id"]: p
        for p in catalog(openai_base_url="https://openrouter.ai/api/v1")
    }
    assert providers["openai"]["default_model"] == "openai/gpt-4o-mini"
    assert "openai/gpt-4o-mini" in providers["openai"]["models"]
    assert "OpenRouter" in providers["openai"]["label"]


def test_validate_selection_allows_empty_override():
    assert validate_selection(None, None) == (None, None)
    assert validate_selection("", "   ") == (None, None)


def test_validate_selection_rejects_unknown_provider():
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        validate_selection("does-not-exist", "some-model")


def test_validate_selection_requires_provider_when_model_is_given():
    with pytest.raises(ValueError, match="Select a provider"):
        validate_selection(None, "gpt-4o-mini")


def test_validate_selection_rejects_bad_model_names(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    with pytest.raises(ValueError, match="Invalid model name"):
        validate_selection("gemini", "gemini 2.5 flash")


def test_validate_selection_rejects_unconfigured_provider(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="not configured"):
        validate_selection("openai", "gpt-4o-mini")


def test_validate_selection_fills_default_model(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test")
    assert validate_selection("GROQ", None) == ("groq", "qwen/qwen3.8-27b")


def test_validate_selection_requires_vendor_prefix_on_openrouter_bridge(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-or-v1-test")
    with pytest.raises(ValueError, match="OpenRouter"):
        validate_selection(
            "openai",
            "gpt-4o-mini",
            openai_base_url="https://openrouter.ai/api/v1",
        )

    backend, model = validate_selection(
        "openai",
        "openai/gpt-4o-mini",
        openai_base_url="https://openrouter.ai/api/v1",
    )
    assert (backend, model) == ("openai", "openai/gpt-4o-mini")


def test_selection_payload_and_server_default():
    assert selection_payload("groq", "qwen/qwen3.8-27b") == {
        "_llm_backend": "groq",
        "_llm_model": "qwen/qwen3.8-27b",
    }
    assert selection_payload(None, None) == {}

    class FakeConfig:
        llm_backend = "gemini"
        llm_model = "gemini-2.5-flash"

    assert server_default(FakeConfig()) == {
        "backend": "gemini",
        "model": "gemini-2.5-flash",
    }


# --------------------------------------------------------------------------- #
# Runtime override
# --------------------------------------------------------------------------- #
class _FakeLLM:
    def __init__(self, label: str):
        self.label = label
        self.default_params = {"temperature": 0.2}


class _FakeFactory:
    def __init__(self):
        self.created: list[tuple[str | None, str | None, str | None]] = []

    def create_llm_backend(self, override=None, model_override=None, agent_name=None):
        self.created.append((override, model_override, agent_name))
        return _FakeLLM(f"{override}:{model_override}")


def _bare_agent() -> tuple[Agent, _FakeFactory]:
    agent = object.__new__(Agent)
    agent.config = AgentConfig(name="researcher", role="R", goal="G")
    factory = _FakeFactory()
    agent.factory = factory
    agent.llm = _FakeLLM("base")
    agent._llm_params = {"temperature": 0.7}
    agent._llm_override = None
    agent._base_llm = None
    agent._base_llm_params = {}
    return agent, factory


def test_apply_llm_override_swaps_and_restores():
    agent, factory = _bare_agent()
    base = agent.llm

    agent._apply_llm_override("groq", "qwen/qwen3.8-27b")

    assert factory.created == [("groq", "qwen/qwen3.8-27b", "researcher")]
    assert agent.llm.label == "groq:qwen/qwen3.8-27b"
    assert agent._llm_override == {
        "backend": "groq",
        "model": "qwen/qwen3.8-27b",
    }
    assert agent._llm_params == {"temperature": 0.2}

    # A later task without an override must restore the original LLM.
    agent._apply_llm_override(None, None)
    assert agent.llm is base
    assert agent._llm_override is None
    assert agent._llm_params == {"temperature": 0.7}


class _FakeBus:
    def __init__(self):
        self.published: list[tuple[str, dict]] = []

    async def get_registered_agents(self):
        return {"researcher": {"status": "active"}}

    async def publish_task(self, agent_name, payload):
        self.published.append((agent_name, payload))
        return "task-1"


class _FakeDatabase:
    def append_trace(self, *args, **kwargs):
        return None


def test_delegate_propagates_llm_override():
    agent, _ = _bare_agent()
    agent.bus = _FakeBus()
    agent.database = _FakeDatabase()
    agent.current_job_id = "job-1"
    # Delegation must be enabled for this call.
    agent.config.allow_delegation = True
    agent._llm_override = {"backend": "gemini", "model": "gemini-2.5-flash"}

    task_id = asyncio.run(agent.delegate("researcher", {"query": "hi"}))

    assert task_id == "task-1"
    target, payload = agent.bus.published[0]
    assert target == "researcher"
    assert payload["job_id"] == "job-1"
    assert payload["_llm_backend"] == "gemini"
    assert payload["_llm_model"] == "gemini-2.5-flash"
