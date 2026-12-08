#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Update an existing Laddr deployment.
#
#   ./deploy/update.sh
#
# Steps: (optional) git pull -> backup -> preflight -> build -> recreate ->
# verify. A backup is always taken before new images are built unless
# SKIP_BACKUP=1. The previous images stay on the host, so a rollback is
# possible by checking out the previous commit and re-running deploy.sh.
#
# Environment:
#   ENV_FILE     compose env file (default: .env next to the compose file)
#   SKIP_PULL=1  do not run `git pull` (default: pull when this is a git repo)
#   SKIP_BACKUP=1 skip the pre-update backup (not recommended)
#   TIMEOUT      health-check timeout in seconds (default: 240)
#
# Exit code is non-zero on any failure. Secret values are never printed.
# ---------------------------------------------------------------------------
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
REPO_DIR="$(cd "$COMPOSE_DIR/.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-$COMPOSE_DIR/docker-compose.prod.yml}"
ENV_FILE="${ENV_FILE:-$COMPOSE_DIR/.env}"
SKIP_PULL="${SKIP_PULL:-0}"
SKIP_BACKUP="${SKIP_BACKUP:-0}"
TIMEOUT="${TIMEOUT:-240}"

log() { printf '\n==> %s\n' "$*"; }
die() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

[ -f "$ENV_FILE" ] || die "missing $ENV_FILE"
export ENV_FILE
compose() { docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" "$@"; }

cd "$COMPOSE_DIR"
docker info >/dev/null 2>&1 || die "Docker daemon is not reachable"

if [ "$SKIP_PULL" != "1" ] && git -C "$REPO_DIR" rev-parse --git-dir >/dev/null 2>&1; then
    dirty="$(git -C "$REPO_DIR" status --porcelain)"
    if [ -n "$dirty" ]; then
        die "working tree has local changes; commit/stash them or re-run with SKIP_PULL=1"
    fi
    log "Pulling latest code"
    git -C "$REPO_DIR" pull --ff-only || die "git pull failed (set SKIP_PULL=1 to deploy the current checkout)"
fi

if [ "$SKIP_BACKUP" = "1" ]; then
    log "Backup skipped (SKIP_BACKUP=1)"
else
    log "Backup before update"
    COMPOSE_FILE="$COMPOSE_FILE" ENV_FILE="$ENV_FILE" bash "$SCRIPT_DIR/backup.sh" \
        || die "backup failed; aborting update (set SKIP_BACKUP=1 to override)"
fi

log "Preflight"
COMPOSE_FILE="$COMPOSE_FILE" ENV_FILE="$ENV_FILE" bash "$SCRIPT_DIR/preflight.sh" \
    || die "preflight failed; fix the reported issues and re-run"

log "Build images"
compose build || die "image build failed (the running stack is untouched)"

log "Recreate stack"
compose up -d --remove-orphans || die "compose up failed"

log "Health check"
if ! COMPOSE_FILE="$COMPOSE_FILE" ENV_FILE="$ENV_FILE" TIMEOUT="$TIMEOUT" \
        bash "$SCRIPT_DIR/healthcheck.sh"; then
    printf '\n--- api logs (last 80 lines) ---\n' >&2
    compose logs --tail=80 api >&2 || true
    die "stack did not become healthy after the update"
fi

log "Cleanup"
docker image prune -f >/dev/null 2>&1 || true

git -C "$REPO_DIR" rev-parse --short HEAD 2>/dev/null | sed 's/^/  commit: /' || true
log "Update complete"
