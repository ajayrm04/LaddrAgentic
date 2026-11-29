"""Provider-agnostic LLM error classification and bounded retries.

Only *safe* operations are retried: plain text generation has no external side
effects, so retrying a 429/5xx is fine. Streaming is intentionally not retried
once chunks have been emitted (that would duplicate output).

Quota exhaustion is surfaced as :class:`LLMQuotaExceeded` so the API/worker can
return a clear "quota exceeded" message instead of a generic 500.
"""

from __future__ import annotations

import asyncio
import logging
import random
from typing import Any, Awaitable, Callable, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}


class LLMQuotaExceeded(RuntimeError):
    """The provider rejected the request because quota/rate limits were hit."""

    def __init__(self, provider: str, detail: str = "") -> None:
        self.provider = provider
        message = (
            f"{provider} quota or rate limit exceeded. "
            "Wait a moment and retry, or check your provider billing/limits."
        )
        if detail:
            message = f"{message} ({detail})"
        super().__init__(message)


class LLMTransientError(RuntimeError):
    """The provider returned a retryable server-side error."""


def status_of(exc: BaseException) -> int | None:
    """Best-effort HTTP/grpc status extraction across provider SDKs."""
    for attr in ("status_code", "http_status", "status", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
        name = getattr(value, "name", None)
        if isinstance(name, str):
            if name.upper() == "RESOURCE_EXHAUSTED":
                return 429
            if name.upper() in ("UNAVAILABLE", "DEADLINE_EXCEEDED"):
                return 503

    type_name = type(exc).__name__.lower()
    text = str(exc).lower()

    if "resourceexhausted" in type_name or "ratelimit" in type_name or "toomanyrequests" in type_name:
        return 429
    if "serviceunavailable" in type_name or "internalserver" in type_name:
        return 503

    if "429" in text or "resource exhausted" in text or "quota exceeded" in text or "rate limit" in text:
        return 429
    if "503" in text or "502" in text or "504" in text or "overloaded" in text:
        return 503
    return None


def is_retryable(exc: BaseException) -> bool:
    return status_of(exc) in _RETRYABLE_STATUSES


async def call_with_retry(
    factory: Callable[[], Awaitable[T]],
    *,
    provider: str = "LLM",
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 8.0,
) -> T:
    """Await ``factory()`` with bounded exponential backoff on 429/5xx.

    ``max_attempts`` counts the initial call, so 3 means "try, retry, retry".
    """
    attempts = max(1, int(max_attempts))
    last_exc: BaseException | None = None

    for attempt in range(1, attempts + 1):
        try:
            return await factory()
        except Exception as exc:  # noqa: BLE001 - classified below
            last_exc = exc
            status = status_of(exc)

            if status == 429:
                if attempt >= attempts:
                    logger.warning("%s quota exhausted after %d attempts", provider, attempt)
                    raise LLMQuotaExceeded(provider, type(exc).__name__) from exc
            elif status in _RETRYABLE_STATUSES:
                if attempt >= attempts:
                    logger.error("%s unavailable after %d attempts: %s", provider, attempt, type(exc).__name__)
                    raise LLMTransientError(
                        f"{provider} is temporarily unavailable. Please retry shortly."
                    ) from exc
            else:
                raise

            delay = min(max_delay, base_delay * (2 ** (attempt - 1))) + random.uniform(0, 0.25)
            logger.warning(
                "%s transient error (status=%s, attempt %d/%d); retrying in %.1fs",
                provider,
                status,
                attempt,
                attempts,
                delay,
            )
            await asyncio.sleep(delay)

    # Unreachable, but keeps type checkers happy.
    assert last_exc is not None
    raise last_exc


def friendly_llm_error(exc: BaseException) -> str:
    """Return a user-facing message without leaking provider internals."""
    if isinstance(exc, LLMQuotaExceeded):
        return str(exc)
    if isinstance(exc, LLMTransientError):
        return str(exc)
    status = status_of(exc)
    if status == 429:
        return "LLM quota or rate limit exceeded. Please retry later."
    return "The language model request failed. Check the server logs for details."
