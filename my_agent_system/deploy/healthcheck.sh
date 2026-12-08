#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Verify a running Laddr production stack.
#
#   ./deploy/healthcheck.sh                 # wait for containers + probe API
#   CHECK_PUBLIC=1 ./deploy/healthcheck.sh  # additionally probe https://DOMAIN
#
# Environment:
#   ENV_FILE      compose env file (default: .env next to the compose file)
#   COMPOSE_FILE  compose file (default: ../docker-compose.prod.yml)
#   TIMEOUT       seconds to wait for containers (default: 180)
#   CHECK_PUBLIC  1 to curl the public domain (default: 0)
#
# Exit code is non-zero if any check fails. Secret values are never printed.
# ---------------------------------------------------------------------------
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-$COMPOSE_DIR/docker-compose.prod.yml}"
ENV_FILE="${ENV_FILE:-$COMPOSE_DIR/.env}"
TIMEOUT="${TIMEOUT:-180}"
CHECK_PUBLIC="${CHECK_PUBLIC:-0}"

fail=0
ok()   { printf '  [ok]   %s\n' "$*"; }
bad()  { printf '  [FAIL] %s\n' "$*"; fail=$((fail+1)); }

[ -f "$ENV_FILE" ] || { echo "environment file not found: $ENV_FILE" >&2; exit 1; }
export ENV_FILE
compose() { docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" "$@"; }
env_get() { grep -E "^$1=" "$ENV_FILE" | tail -n1 | cut -d= -f2- || true; }

container_state() {
    local svc="$1" cid=""
    cid="$(compose ps -q "$svc" 2>/dev/null || true)"
    if [ -z "$cid" ]; then
        echo "missing"
        return
    fi
    docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid" 2>/dev/null \
        || echo "unknown"
}

echo "Laddr production health check"
echo "compose: $COMPOSE_FILE"
echo

echo "Containers"
deadline=$(( $(date +%s) + TIMEOUT ))
while :; do
    pending=""
    for svc in postgres redis minio api dashboard caddy docker-proxy; do
        state="$(container_state "$svc")"
        case "$state" in
            healthy|running) ;;
            *) pending="$pending $svc:$state" ;;
        esac
    done
    [ -z "$pending" ] && break
    if [ "$(date +%s)" -ge "$deadline" ]; then
        bad "containers not ready after ${TIMEOUT}s:$pending"
        break
    fi
    sleep 5
done
for svc in postgres redis minio api dashboard caddy docker-proxy; do
    state="$(container_state "$svc")"
    case "$state" in
        healthy|running) ok "$svc ($state)" ;;
        *) : ;; # already reported by the timeout branch
    esac
done

echo
echo "API"
api_code="$(compose exec -T api sh -c 'curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/api/health' 2>/dev/null || true)"
if [ "$api_code" = "200" ]; then
    ok "GET /api/health -> 200"
else
    bad "GET /api/health -> ${api_code:-no response} (inspect: docker compose logs --tail=100 api)"
fi

dash_code="$(compose exec -T dashboard sh -c 'curl -s -o /dev/null -w "%{http_code}" http://localhost:5173/health' 2>/dev/null || true)"
if [ "$dash_code" = "200" ]; then
    ok "dashboard /health -> 200"
else
    bad "dashboard /health -> ${dash_code:-no response} (inspect: docker compose logs --tail=100 dashboard)"
fi

echo
echo "Published ports"
port_problem=0
while read -r svc ports; do
    [ -n "$svc" ] || continue
    [ "$svc" = "caddy" ] && continue
    case "$ports" in
        *"->"*)
            bad "$svc publishes host ports: $ports"
            port_problem=1
            ;;
    esac
done < <(compose ps --format '{{.Service}} {{.Ports}}' 2>/dev/null || true)
[ "$port_problem" -eq 0 ] && ok "only caddy publishes ports"

if [ "$CHECK_PUBLIC" = "1" ]; then
    echo
    echo "Public endpoint"
    domain="$(env_get LADDR_DOMAIN)"
    if [ -z "$domain" ]; then
        bad "CHECK_PUBLIC=1 but LADDR_DOMAIN is unset"
    else
        code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 "https://$domain/api/health" || true)"
        if [ "$code" = "200" ]; then
            ok "https://$domain/api/health -> 200"
        else
            bad "https://$domain/api/health -> ${code:-no response} (DNS/TLS/Caddy)"
        fi
        code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 "https://$domain/api/jobs" || true)"
        if [ "$code" = "401" ]; then
            ok "https://$domain/api/jobs -> 401 without a session"
        else
            bad "https://$domain/api/jobs -> ${code:-no response} (expected 401)"
        fi
    fi
fi

echo
if [ "$fail" -gt 0 ]; then
    echo "RESULT: $fail failing check(s)"
    exit 1
fi
echo "RESULT: healthy"
