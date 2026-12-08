#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Laddr backup: PostgreSQL dump + MinIO object data.
#
#   ENV_FILE=my_agent_system/.env.prodtest ./deploy/backup.sh
#
# Environment:
#   ENV_FILE         optional compose env file (default: .env next to compose)
#   BACKUP_DIR       destination (default /var/backups/laddr)
#   RETENTION_DAYS   how long to keep backups (default 14)
#   COMPOSE_FILE     compose file (default ../docker-compose.prod.yml)
#
# Notes:
#   * pg_dump runs inside the postgres container over the local socket, so no
#     password ever appears in a command line or log.
#   * The newest backup is never deleted by retention.
#   * Exit code is non-zero if any step fails.
# ---------------------------------------------------------------------------
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-$COMPOSE_DIR/docker-compose.prod.yml}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/laddr}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
LOG_FILE="$BACKUP_DIR/backup.log"

log() { printf '%s [backup] %s\n' "$(date -u +%FT%TZ)" "$*" | tee -a "$LOG_FILE" >&2; }
die() { log "ERROR: $*"; exit 1; }

mkdir -p "$BACKUP_DIR" || die "cannot create $BACKUP_DIR"
chmod 700 "$BACKUP_DIR" 2>/dev/null || true
touch "$LOG_FILE" 2>/dev/null || true

cd "$COMPOSE_DIR" || die "cannot cd to $COMPOSE_DIR"

COMPOSE_ENV_ARGS=()
if [ -n "${ENV_FILE:-}" ]; then
    COMPOSE_ENV_ARGS+=(--env-file "$ENV_FILE")
    export ENV_FILE
fi

log "starting backup -> $BACKUP_DIR"

# --- PostgreSQL -----------------------------------------------------------
DB_FILE="$BACKUP_DIR/laddr-db-$STAMP.dump"
log "dumping database"
if ! docker compose ${COMPOSE_ENV_ARGS[@]:-} -f "$COMPOSE_FILE" exec -T postgres \
        sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$DB_FILE"; then
    rm -f "$DB_FILE"
    die "postgres dump failed"
fi
[ -s "$DB_FILE" ] || { rm -f "$DB_FILE"; die "postgres dump is empty"; }
log "database dump: $(du -h "$DB_FILE" | cut -f1)"

# --- MinIO / object storage ----------------------------------------------
VOL="$(docker volume ls -q --filter label=com.docker.compose.volume=minio_data | head -n1 || true)"
if [ -n "$VOL" ]; then
    OBJ_NAME="laddr-objects-$STAMP.tar.gz"
    log "archiving object storage volume $VOL"
    if ! docker run --rm \
            -v "$VOL":/data:ro \
            -v "$BACKUP_DIR":/backup \
            alpine:3.20 sh -c "tar czf /backup/$OBJ_NAME -C /data ."; then
        rm -f "$BACKUP_DIR/$OBJ_NAME"
        die "object storage backup failed"
    fi
    log "object archive: $(du -h "$BACKUP_DIR/$OBJ_NAME" | cut -f1)"
else
    log "WARNING: minio_data volume not found; skipped object storage"
fi

# --- Checksums ------------------------------------------------------------
( cd "$BACKUP_DIR" && sha256sum "laddr-db-$STAMP.dump" > "laddr-$STAMP.sha256" ) \
    || die "checksum failed"

# --- Retention (keep the newest file set regardless of age) ---------------
NEWEST="$(ls -1t "$BACKUP_DIR"/laddr-* 2>/dev/null | head -n1 || true)"
find "$BACKUP_DIR" -maxdepth 1 -type f -name 'laddr-*' -mtime +"$RETENTION_DAYS" -print0 2>/dev/null \
    | while IFS= read -r -d '' old; do
        if [ "$old" = "$NEWEST" ]; then
            continue
        fi
        log "removing expired backup: $(basename "$old")"
        rm -f "$old"
    done

log "backup complete ($STAMP)"
