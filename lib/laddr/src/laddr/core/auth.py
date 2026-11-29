"""Server-side dashboard session authentication.

The dashboard never receives the backend API key. Instead:

    browser --(session cookie)--> dashboard nginx --(X-API-Key)--> API

This module implements the *session* half: credential validation against
``LADDR_DASH_USERS`` and stateless, HMAC-signed session tokens carried in an
HttpOnly cookie.

Tokens are ``<base64url(payload)>.<base64url(hmac_sha256(payload))>`` where the
payload is compact JSON ``{"u": <username>, "iat": <ts>, "exp": <ts>}``.
Because the token is signed with a server-side secret it can be validated
without a database lookup, which keeps the hot path cheap and lets nginx's
``auth_request`` subrequest validate it on every API/WebSocket call.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import time
from typing import Any

logger = logging.getLogger(__name__)

SESSION_COOKIE = "laddr_session"
_DEFAULT_TTL_SECONDS = 7 * 24 * 60 * 60
_SECRET_DERIVATION_LABEL = b"laddr-session-v1"


# --------------------------------------------------------------------------- #
# Encoding helpers
# --------------------------------------------------------------------------- #
def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _sign(body: str, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    return _b64e(digest)


# --------------------------------------------------------------------------- #
# Credentials
# --------------------------------------------------------------------------- #
def parse_dash_users(raw: str | None) -> dict[str, str]:
    """Parse ``user1:pass1,user2:pass2`` into a mapping.

    Passwords may contain ``:`` (only the first separator is significant) and
    blank entries are ignored.
    """
    users: dict[str, str] = {}
    if not raw:
        return users
    for pair in raw.split(","):
        pair = pair.strip()
        if not pair or ":" not in pair:
            continue
        username, password = pair.split(":", 1)
        username = username.strip()
        if username:
            users[username] = password
    return users


def verify_dashboard_credentials(
    username: str,
    password: str,
    dash_users: str | None,
) -> bool:
    """Constant-time credential check against the configured user list."""
    users = parse_dash_users(dash_users)
    if not users:
        return False

    supplied_user = (username or "").encode("utf-8")
    supplied_pass = (password or "").encode("utf-8")

    matched = False
    # Iterate over every user so the response time does not reveal which
    # usernames exist.
    for known_user, known_pass in users.items():
        user_ok = hmac.compare_digest(supplied_user, known_user.encode("utf-8"))
        pass_ok = hmac.compare_digest(supplied_pass, known_pass.encode("utf-8"))
        if user_ok and pass_ok:
            matched = True
    return matched


# --------------------------------------------------------------------------- #
# Session secret resolution
# --------------------------------------------------------------------------- #
def resolve_session_secret(
    explicit: str | None = None,
    api_key: str | None = None,
    dash_users: str | None = None,
) -> tuple[str, str]:
    """Return ``(secret, source)`` for signing session cookies.

    Preference order:
      1. ``LADDR_SESSION_SECRET`` (recommended in production)
      2. derived from ``LADDR_API_KEY``
      3. derived from ``LADDR_DASH_USERS``
      4. random per-process value (development only, sessions end on restart)
    """
    if explicit:
        return explicit, "LADDR_SESSION_SECRET"

    if api_key:
        derived = hmac.new(api_key.encode("utf-8"), _SECRET_DERIVATION_LABEL, hashlib.sha256).hexdigest()
        return derived, "derived:api_key"

    if dash_users:
        derived = hmac.new(dash_users.encode("utf-8"), _SECRET_DERIVATION_LABEL, hashlib.sha256).hexdigest()
        return derived, "derived:dash_users"

    return secrets.token_urlsafe(48), "ephemeral"


def warn_if_ephemeral(source: str) -> None:
    if source == "ephemeral":
        logger.warning(
            "LADDR_SESSION_SECRET is not set and no API key/dashboard users are "
            "configured; sessions will be invalidated on restart."
        )


# --------------------------------------------------------------------------- #
# Token creation / validation
# --------------------------------------------------------------------------- #
def create_session_token(username: str, secret: str, ttl_seconds: int = _DEFAULT_TTL_SECONDS) -> str:
    now = int(time.time())
    payload = {"u": username, "iat": now, "exp": now + int(ttl_seconds)}
    body = _b64e(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    return f"{body}.{_sign(body, secret)}"


def verify_session_token(token: str | None, secret: str) -> dict[str, Any] | None:
    """Return the decoded payload when the token is authentic and unexpired."""
    if not token or not secret or "." not in token:
        return None

    body, _, signature = token.rpartition(".")
    if not body or not signature:
        return None

    expected = _sign(body, secret)
    if not hmac.compare_digest(signature, expected):
        return None

    try:
        payload = json.loads(_b64d(body))
    except Exception:
        return None

    if not isinstance(payload, dict):
        return None

    username = payload.get("u")
    expires = payload.get("exp")
    if not isinstance(username, str) or not username:
        return None
    if not isinstance(expires, int) or expires < int(time.time()):
        return None

    return payload


# --------------------------------------------------------------------------- #
# Cookie helpers
# --------------------------------------------------------------------------- #
def session_ttl_seconds(hours: Any) -> int:
    try:
        value = float(hours)
    except (TypeError, ValueError):
        return _DEFAULT_TTL_SECONDS
    if value <= 0:
        return _DEFAULT_TTL_SECONDS
    return int(value * 3600)


def cookie_secure(request_headers: dict[str, str] | Any, configured: str | bool | None = None) -> bool:
    """Decide whether the session cookie should carry ``Secure``.

    ``configured`` may be ``True``/``False``/``"auto"``. In auto mode the
    ``X-Forwarded-Proto`` header set by the reverse proxy is used, falling back
    to plain HTTP (local development).
    """
    if isinstance(configured, bool):
        return configured

    value = (str(configured).strip().lower() if configured is not None else "auto")
    if value in ("true", "1", "yes", "on"):
        return True
    if value in ("false", "0", "no", "off"):
        return False

    try:
        proto = request_headers.get("x-forwarded-proto") or request_headers.get("X-Forwarded-Proto") or ""
    except Exception:
        proto = ""
    return proto.split(",")[0].strip().lower() == "https"


def env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")
