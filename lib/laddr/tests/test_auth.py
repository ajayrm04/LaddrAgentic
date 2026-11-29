"""Unit tests for server-side dashboard sessions and rate limiting."""

from __future__ import annotations

import asyncio
import base64
import json

import pytest

from laddr.core.auth import (
    cookie_secure,
    create_session_token,
    parse_dash_users,
    resolve_session_secret,
    session_ttl_seconds,
    verify_dashboard_credentials,
    verify_session_token,
)
from laddr.core.ratelimit import RateLimiter, _MemoryBackend, client_ip


# --------------------------------------------------------------------------- #
# Credentials
# --------------------------------------------------------------------------- #
def test_parse_dash_users_handles_colons_and_spaces():
    assert parse_dash_users("admin:secret, ops:p:a:ss ") == {"admin": "secret", "ops": "p:a:ss"}
    assert parse_dash_users("") == {}
    assert parse_dash_users(None) == {}
    assert parse_dash_users("broken-entry") == {}


def test_credentials_are_validated():
    users = "admin:secret"
    assert verify_dashboard_credentials("admin", "secret", users)
    assert not verify_dashboard_credentials("admin", "wrong", users)
    assert not verify_dashboard_credentials("nobody", "secret", users)
    assert not verify_dashboard_credentials("admin", "secret", None)


# --------------------------------------------------------------------------- #
# Tokens
# --------------------------------------------------------------------------- #
def test_session_token_roundtrip():
    token = create_session_token("admin", "secret", ttl_seconds=60)
    payload = verify_session_token(token, "secret")
    assert payload is not None
    assert payload["u"] == "admin"
    assert payload["exp"] > payload["iat"]


def test_session_token_rejects_wrong_secret_and_tampering():
    token = create_session_token("admin", "secret", ttl_seconds=60)
    assert verify_session_token(token, "other-secret") is None
    assert verify_session_token(token + "x", "secret") is None
    assert verify_session_token("garbage", "secret") is None
    assert verify_session_token(None, "secret") is None

    body, _, signature = token.rpartition(".")
    forged_body = (
        base64.urlsafe_b64encode(json.dumps({"u": "evil", "exp": 9999999999}).encode())
        .rstrip(b"=")
        .decode()
    )
    assert verify_session_token(f"{forged_body}.{signature}", "secret") is None


def test_expired_token_is_rejected():
    token = create_session_token("admin", "secret", ttl_seconds=-1)
    assert verify_session_token(token, "secret") is None


def test_secret_resolution_precedence_and_stability():
    explicit, source = resolve_session_secret("explicit", "api-key", "u:p")
    assert (explicit, source) == ("explicit", "LADDR_SESSION_SECRET")

    derived_a, source_a = resolve_session_secret(None, "api-key", "u:p")
    derived_b, _ = resolve_session_secret(None, "api-key", "u:p")
    assert source_a == "derived:api_key"
    assert derived_a == derived_b
    assert len(derived_a) == 64


# --------------------------------------------------------------------------- #
# Cookies
# --------------------------------------------------------------------------- #
def test_cookie_secure_modes():
    assert cookie_secure({"x-forwarded-proto": "https"}, "auto") is True
    assert cookie_secure({"x-forwarded-proto": "http"}, "auto") is False
    assert cookie_secure({}, "auto") is False
    assert cookie_secure({}, "true") is True
    assert cookie_secure({}, "false") is False
    assert cookie_secure({}, False) is False


def test_session_ttl_parsing():
    assert session_ttl_seconds(1) == 3600
    assert session_ttl_seconds("bad") == 7 * 24 * 3600
    assert session_ttl_seconds(0) == 7 * 24 * 3600


# --------------------------------------------------------------------------- #
# Rate limiting
# --------------------------------------------------------------------------- #
def test_memory_rate_limiter_blocks_after_limit():
    limiter = RateLimiter(limit=2, window_seconds=60, backend=_MemoryBackend())

    async def scenario():
        first = await limiter.hit("1.2.3.4")
        second = await limiter.hit("1.2.3.4")
        third = await limiter.hit("1.2.3.4")
        other = await limiter.hit("5.6.7.8")
        return first, second, third, other

    first, second, third, other = asyncio.run(scenario())
    assert first.allowed and second.allowed
    assert not third.allowed
    assert third.retry_after > 0
    assert other.allowed


class _FakeRequest:
    def __init__(self, headers, host="10.0.0.1"):
        self.headers = headers
        self.client = type("Client", (), {"host": host})()


def test_client_ip_prefers_proxy_header_when_trusted():
    assert client_ip(_FakeRequest({"x-real-ip": "9.9.9.9"})) == "9.9.9.9"
    assert client_ip(_FakeRequest({"x-forwarded-for": "8.8.8.8, 1.1.1.1"})) == "8.8.8.8"
    assert client_ip(_FakeRequest({})) == "10.0.0.1"
    assert client_ip(_FakeRequest({"x-real-ip": "9.9.9.9"}), trust_proxy_headers=False) == "10.0.0.1"
