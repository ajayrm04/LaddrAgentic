#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Pre-deployment checks for the production stack.
#
#   ./deploy/preflight.sh
#
# Fails loudly on missing/placeholder/weak secrets and validates the compose
# file. It never prints secret values.
# ---------------------------------------------------------------------------
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
ENV_FILE="${ENV_FILE:-$COMPOSE_DIR/.env}"
COMPOSE_FILE="${COMPOSE_FILE:-$COMPOSE_DIR/docker-compose.prod.yml}"

fail=0
warn=0
ok()   { printf '  [ok]   %s\n' "$*"; }
bad()  { printf '  [FAIL] %s\n' "$*"; fail=$((fail+1)); }
note() { printf '  [warn] %s\n' "$*"; warn=$((warn+1)); }

echo "Laddr production preflight"
echo "env: $ENV_FILE"
echo

[ -f "$ENV_FILE" ] || { bad "environment file not found"; exit 1; }

get() { grep -E "^$1=" "$ENV_FILE" | tail -n1 | cut -d= -f2- || true; }

require() {
    local name="$1" min="${2:-1}" value
    value="$(get "$name")"
    if [ -z "$value" ]; then
        bad "$name is missing"
        return
    fi
    case "$value" in
        *CHANGE_ME*|*changeme*|*example.com*)
            bad "$name still contains a placeholder"; return ;;
    esac
    if [ "${#value}" -lt "$min" ]; then
        bad "$name is too short (need >= $min chars)"; return
    fi
    ok "$name"
}

echo "Secrets"
require LADDR_API_KEY 32
require LADDR_SESSION_SECRET 32
require LADDR_DASH_USERS 10
require POSTGRES_PASSWORD 12
require STORAGE_ACCESS_KEY 8
require STORAGE_SECRET_KEY 12
require GEMINI_API_KEY 10
require LADDR_DOMAIN 3

echo
echo "Weak defaults"
DASH="$(get LADDR_DASH_USERS)"
case "$DASH" in
    *:admin) bad "dashboard password is 'admin'" ;;
    *:password|*:changeme) bad "dashboard password is a known default" ;;
    *) ok "dashboard password is not a default" ;;
esac
[ "$(get POSTGRES_PASSWORD)" = "laddr_password" ] && bad "POSTGRES_PASSWORD is the development default" || ok "postgres password is not the development default"
[ "$(get STORAGE_SECRET_KEY)" = "minioadmin123" ] && bad "STORAGE_SECRET_KEY is the development default" || ok "storage secret is not the development default"

echo
echo "File permissions"
perms="$(stat -c '%a' "$ENV_FILE" 2>/dev/null || echo '')"
if [ -n "$perms" ] && [ "$perms" != "600" ]; then
    note "chmod 600 $ENV_FILE (currently $perms)"
else
    ok "env file permissions"
fi

echo
echo "Compose"
if docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" config -q; then
    ok "compose configuration is valid"
else
    bad "compose configuration is invalid"
fi

echo
if [ "$fail" -gt 0 ]; then
    echo "RESULT: $fail blocking issue(s), $warn warning(s)"
    exit 1
fi
echo "RESULT: ready ($warn warning(s))"
