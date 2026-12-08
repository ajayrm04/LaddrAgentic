#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# One-shot production deploy: validate, build, start, verify.
#
#   ./deploy/deploy.sh
#
# Assumes my_agent_system/.env exists (copy .env.production.example and fill it
# in). Env overrides:
#   ENV_FILE    compose env file (default: .env next to the compose file)
#   PULL=1      pass --pull to the image build (refresh base images)
#   TIMEOUT     health-check timeout in seconds (default: 240)
#
# Exit code is non-zero on any failure. Secret values are never printed.
# ---------------------------------------------------------------------------
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-$COMPOSE_DIR/docker-compose.prod.yml}"
ENV_FILE="${ENV_FILE:-$COMPOSE_DIR/.env}"
PULL="${PULL:-0}"
TIMEOUT="${TIMEOUT:-240}"

log()  { printf '\n==> %s\n' "$*"; }
die()  { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

[ -f "$ENV_FILE" ] || die "missing $ENV_FILE
  cp .env.production.example .env
  # fill in every CHANGE_ME value, then: chmod 600 .env"

export ENV_FILE
compose() { docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" "$@"; }

cd "$COMPOSE_DIR"
docker info >/dev/null 2>&1 || die "Docker daemon is not reachable (is docker running?)"

log "Preflight"
COMPOSE_FILE="$COMPOSE_FILE" ENV_FILE="$ENV_FILE" bash "$SCRIPT_DIR/preflight.sh" \
    || die "preflight failed; fix the reported issues and re-run"

log "Build images"
build_args=(build)
[ "$PULL" = "1" ] && build_args+=(--pull)
compose "${build_args[@]}" || die "image build failed"

log "Start stack"
compose up -d --remove-orphans || die "compose up failed"

log "Containers"
compose ps || true

log "Health check"
if ! COMPOSE_FILE="$COMPOSE_FILE" ENV_FILE="$ENV_FILE" TIMEOUT="$TIMEOUT" \
        bash "$SCRIPT_DIR/healthcheck.sh"; then
    printf '\n--- api logs (last 80 lines) ---\n' >&2
    compose logs --tail=80 api >&2 || true
    printf '\n--- dashboard logs (last 40 lines) ---\n' >&2
    compose logs --tail=40 dashboard >&2 || true
    die "stack did not become healthy"
fi

domain="$(grep -E '^LADDR_DOMAIN=' "$ENV_FILE" | tail -n1 | cut -d= -f2- || true)"
log "Deployed"
printf '  Dashboard: https://%s\n' "${domain:-<LADDR_DOMAIN>}"
printf '  Health:    https://%s/api/health\n' "${domain:-<LADDR_DOMAIN>}"
printf '  Logs:      docker compose -f %s logs -f api\n' "$COMPOSE_FILE"
