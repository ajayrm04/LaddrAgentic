#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Laddr restore: PostgreSQL + MinIO object data.
#
#   ENV_FILE=my_agent_system/.env.prodtest ./deploy/restore.sh /tmp/laddr-backup/laddr-db-*.dump
#
# Add --yes to skip the interactive confirmation (for automation/testing).
#
# This is destructive: it replaces the current database contents. Stop the
# stack first (the script does it for you) and take a fresh backup before
# restoring anything over live data.
# ---------------------------------------------------------------------------
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-$COMPOSE_DIR/docker-compose.prod.yml}"

DUMP="${1:-}"
ASSUME_YES="${2:-}"
[ -n "$DUMP" ] || { echo "usage: $0 <db.dump> [--yes]" >&2; exit 2; }
[ -f "$DUMP" ] || { echo "ERROR: $DUMP not found" >&2; exit 2; }

COMPOSE_ENV_ARGS=()
if [ -n "${ENV_FILE:-}" ]; then
    COMPOSE_ENV_ARGS+=(--env-file "$ENV_FILE")
    export ENV_FILE
fi

log() { printf '%s [restore] %s\n' "$(date -u +%FT%TZ)" "$*"; }

if [ "$ASSUME_YES" != "--yes" ]; then
    echo "This will REPLACE the current database with: $DUMP"
    read -r -p "Type 'restore' to continue: " answer
    [ "$answer" = "restore" ] || { echo "aborted"; exit 1; }
fi

cd "$COMPOSE_DIR" || exit 1

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BASE="$(basename "$DUMP" | sed -E 's/^laddr-db-(.*)\.dump$/\1/')"
CANDIDATE="$(dirname "$DUMP")/laddr-objects-$BASE.tar.gz"
OBJECTS=""
[ -f "$CANDIDATE" ] && OBJECTS="$CANDIDATE"

log "stopping application services"
docker compose ${COMPOSE_ENV_ARGS[@]:-} -f "$COMPOSE_FILE" stop api dashboard coordinator_worker researcher_worker analyst_worker summarizer_worker || true

log "restoring database"
if ! docker compose ${COMPOSE_ENV_ARGS[@]:-} -f "$COMPOSE_FILE" exec -T postgres \
        sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' < "$DUMP"; then
    log "WARNING: pg_restore reported errors (often harmless for missing objects)"
fi

if [ -n "$OBJECTS" ] && [ -f "$OBJECTS" ]; then
    VOL="$(docker volume ls -q --filter label=com.docker.compose.volume=minio_data | head -n1 || true)"
    if [ -n "$VOL" ]; then
        log "restoring object storage from $(basename "$OBJECTS")"
        docker run --rm -v "$VOL":/data -v "$(cd "$(dirname "$OBJECTS")" && pwd)":/backup alpine:3.20 \
            sh -c "rm -rf /data/* && tar xzf /backup/$(basename "$OBJECTS") -C /data"
    fi
else
    log "no object archive found next to the dump; skipped object storage"
fi

log "starting services"
docker compose ${COMPOSE_ENV_ARGS[@]:-} -f "$COMPOSE_FILE" start postgres redis minio
docker compose ${COMPOSE_ENV_ARGS[@]:-} -f "$COMPOSE_FILE" up -d
log "restore complete"
