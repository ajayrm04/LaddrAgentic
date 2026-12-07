"""Curated catalogue of LLM providers/models exposed to the dashboard.

The dashboard allows the operator to choose a provider/model for a single
prompt run.  This module is deliberately dependency-free (it does not import
``LaddrConfig`` or any optional SDK) so it can be used from the API layer and
from unit tests without side effects.

Provider credentials are never returned to the dashboard: only a boolean that
reports whether the server has a key configured for that provider.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ProviderSpec:
    """Static description of a provider and the models we suggest for it."""

    id: str
    label: str
    config_attr: str
    env_keys: tuple[str, ...]
    default_model: str
    models: tuple[str, ...]
    notes: str | None = None

    def is_configured(self, config: Any | None = None) -> bool:
        """Return True when a key for this provider is available.

        ``config`` (a ``LaddrConfig`` instance) is preferred because pydantic
        settings also read the project ``.env`` file without exporting those
        values to ``os.environ``.  Falling back to the process environment
        keeps the helper usable in tests and CLI contexts.
        """
        if config is not None:
            value = getattr(config, self.config_attr, None)
            if value is not None:
                return bool(str(value).strip())
        return any(bool((os.environ.get(key) or "").strip()) for key in self.env_keys)


PROVIDERS: tuple[ProviderSpec, ...] = (
    ProviderSpec(
        id="gemini",
        label="Google Gemini",
        config_attr="gemini_api_key",
        env_keys=("GEMINI_API_KEY",),
        default_model="gemini-2.5-flash",
        models=("gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"),
        notes="Gemini models are called through the Google Generative AI SDK.",
    ),
    ProviderSpec(
        id="groq",
        label="Groq",
        config_attr="groq_api_key",
        env_keys=("GROQ_API_KEY",),
        default_model="qwen/qwen3.8-27b",
        models=("qwen/qwen3.8-27b", "openai/gpt-oss-120b", "llama-3.3-70b-versatile"),
        notes="Qwen 3.8 27B is a Groq preview model and may be retired.",
    ),
    ProviderSpec(
        id="openai",
        label="OpenAI",
        config_attr="openai_api_key",
        env_keys=("OPENAI_API_KEY",),
        default_model="gpt-4o-mini",
        models=("gpt-4o-mini", "gpt-4o", "gpt-4.1-mini"),
        notes="Honours OPENAI_BASE_URL for OpenAI-compatible gateways.",
    ),
    ProviderSpec(
        id="openrouter",
        label="OpenRouter",
        config_attr="openrouter_api_key",
        env_keys=("OPENROUTER_API_KEY",),
        default_model="openai/gpt-4o-mini",
        models=("openai/gpt-4o-mini", "google/gemini-2.5-flash", "qwen/qwen3.8-27b"),
        notes="OpenAI-compatible gateway; use fully-qualified model IDs.",
    ),
)

PROVIDER_BY_ID: dict[str, ProviderSpec] = {p.id: p for p in PROVIDERS}

# Per-run overrides also accept the backends that already exist in config so an
# operator can point the dashboard at a custom/self-hosted setup if desired.
VALID_BACKENDS: frozenset[str] = frozenset(PROVIDER_BY_ID) | frozenset(
    {"noop", "anthropic", "grok", "ollama", "http"}
)

# OpenRouter uses its own model naming (``vendor/model``).  When the OpenAI
# provider is pointed at OpenRouter through OPENAI_BASE_URL we surface those
# slugs instead of the native OpenAI model names so the UI cannot submit an ID
# that the gateway will reject.
_OPENROUTER_OPENAI_MODELS: tuple[str, ...] = (
    "openai/gpt-4o-mini",
    "openai/gpt-4o",
    "google/gemini-2.5-flash",
)
_OPENROUTER_OPENAI_DEFAULT = "openai/gpt-4o-mini"


def _is_openrouter_base_url(base_url: str | None) -> bool:
    return bool(base_url and "openrouter.ai" in base_url.lower())


def _specs(openai_base_url: str | None = None) -> tuple[ProviderSpec, ...]:
    """Return the provider catalogue, adapting OpenAI when it proxies OpenRouter."""
    if not _is_openrouter_base_url(openai_base_url):
        return PROVIDERS
    return tuple(
        ProviderSpec(
            id=p.id,
            label=f"{p.label} (via OpenRouter)" if p.id == "openai" else p.label,
            config_attr=p.config_attr,
            env_keys=p.env_keys,
            default_model=_OPENROUTER_OPENAI_DEFAULT if p.id == "openai" else p.default_model,
            models=_OPENROUTER_OPENAI_MODELS if p.id == "openai" else p.models,
            notes=(
                "OPENAI_BASE_URL points at OpenRouter; use OpenRouter model IDs."
                if p.id == "openai"
                else p.notes
            ),
        )
        for p in PROVIDERS
    )


def catalog(config: Any | None = None, openai_base_url: str | None = None) -> list[dict[str, Any]]:
    """Build the JSON-serialisable catalogue for ``GET /api/llm/providers``."""
    return [
        {
            "id": spec.id,
            "label": spec.label,
            "configured": spec.is_configured(config),
            "default_model": spec.default_model,
            "models": list(spec.models),
            "notes": spec.notes,
            "env_keys": list(spec.env_keys),
        }
        for spec in _specs(openai_base_url)
    ]


def server_default(config: Any | None) -> dict[str, str | None]:
    """Return the backend/model the server uses when no override is supplied."""
    if config is None:
        return {"backend": None, "model": None}
    return {
        "backend": getattr(config, "llm_backend", None),
        "model": getattr(config, "llm_model", None),
    }


def validate_selection(
    backend: str | None,
    model: str | None,
    config: Any | None = None,
    openai_base_url: str | None = None,
) -> tuple[str | None, str | None]:
    """Normalise and validate a per-run provider/model selection.

    Returns the cleaned ``(backend, model)`` pair.  Raises ``ValueError`` with a
    user-facing message when the selection cannot be honoured.  An entirely
    empty selection is allowed and means "use the server default".
    """
    backend = (backend or "").strip().lower() or None
    model = (model or "").strip() or None

    if backend is None and model is None:
        return None, None
    if backend is None:
        raise ValueError("Select a provider when choosing a model.")
    if backend not in VALID_BACKENDS:
        raise ValueError(f"Unknown LLM provider '{backend}'.")

    spec = next((p for p in _specs(openai_base_url) if p.id == backend), None)
    if model is None:
        model = spec.default_model if spec else None

    if model is not None:
        if len(model) > 200 or any(ch.isspace() for ch in model):
            raise ValueError("Invalid model name.")

    if spec is not None and not spec.is_configured(config):
        env_hint = " or ".join(spec.env_keys)
        raise ValueError(
            f"{spec.label} is not configured on the server. "
            f"Add {env_hint} to the environment and restart the stack."
        )

    if (
        backend == "openai"
        and _is_openrouter_base_url(openai_base_url)
        and model is not None
        and "/" not in model
    ):
        raise ValueError(
            "OPENAI_BASE_URL points at OpenRouter, so the model must use an "
            "OpenRouter ID such as 'openai/gpt-4o-mini'."
        )

    return backend, model


def selection_payload(
    backend: str | None,
    model: str | None,
) -> dict[str, str]:
    """Build the private task-payload keys understood by the runtime."""
    payload: dict[str, str] = {}
    if backend:
        payload["_llm_backend"] = backend
    if model:
        payload["_llm_model"] = model
    return payload
