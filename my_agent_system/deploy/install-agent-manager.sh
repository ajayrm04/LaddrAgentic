#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Install/update the host-side Agent Manager used by the dashboard Agents page.
#
#   sudo ./deploy/install-agent-manager.sh
#
# What it does:
#   * creates a virtualenv for the manager outside the git checkout
#   * installs the repository's laddr package into it
#   * generates a shared AGENT_MANAGER_TOKEN in .env (used by nginx) and
#     /etc/laddr/agent-manager.env (used by systemd)
#   * installs and starts the laddr-agent-manager systemd service
#
# Re-run it after pulling a new version of agent_manager.py.
# ---------------------------------------------------------------------------
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
REPO_DIR="$(cd "$COMPOSE_DIR/.." && pwd)"
ENV_FILE="${ENV_FILE:-$COMPOSE_DIR/.env}"

VENV_DIR="${AGENT_MANAGER_VENV:-/opt/laddr-manager/venv}"
MANAGER_ENV_FILE="${AGENT_MANAGER_ENV_FILE:-/etc/laddr/agent-manager.env}"
SERVICE_NAME="laddr-agent-manager"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"
PORT="${AGENT_MANAGER_PORT:-8765}"

log() { printf '\n==> %s\n' "$*"; }
die() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "run with sudo: sudo $0"
[ -f "$ENV_FILE" ] || die "missing $ENV_FILE"
command -v docker >/dev/null || die "docker is not installed"
command -v systemctl >/dev/null || die "systemd is not available"

RUN_USER="${SUDO_USER:-ubuntu}"
id "$RUN_USER" >/dev/null 2>&1 || RUN_USER="ubuntu"
RUN_GROUP="$(id -gn "$RUN_USER")"

log "Shared token"
TOKEN="$(grep -E '^AGENT_MANAGER_TOKEN=' "$ENV_FILE" | tail -n1 | cut -d= -f2- || true)"
case "$TOKEN" in
    "" | *CHANGE_ME*)
        TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
        ;;
esac
if grep -qE '^AGENT_MANAGER_TOKEN=' "$ENV_FILE"; then
    sed -i "s|^AGENT_MANAGER_TOKEN=.*|AGENT_MANAGER_TOKEN=${TOKEN}|" "$ENV_FILE"
else
    printf '\n# Shared secret between dashboard nginx and the host Agent Manager.\nAGENT_MANAGER_TOKEN=%s\n' \
        "$TOKEN" >> "$ENV_FILE"
fi
chmod 600 "$ENV_FILE"

log "Python environment"
if [ ! -x "$VENV_DIR/bin/python" ]; then
    python3 -m venv "$VENV_DIR" 2>/dev/null || {
        apt-get update
        apt-get install -y python3-venv
        python3 -m venv "$VENV_DIR"
    }
fi
"$VENV_DIR/bin/python" -m pip install --quiet --upgrade pip
BUILD_DIR="$(mktemp -d)"
trap 'rm -rf "$BUILD_DIR"' EXIT
cp -a "$REPO_DIR/lib/laddr/." "$BUILD_DIR/"
"$VENV_DIR/bin/python" -m pip install --quiet "$BUILD_DIR"

log "Manager environment"
install -d -m 750 -o root -g root /etc/laddr
umask 077
cat > "$MANAGER_ENV_FILE" <<EOF
AGENT_MANAGER_TOKEN=$TOKEN
AGENT_MANAGER_HOST=0.0.0.0
AGENT_MANAGER_PORT=$PORT
AGENT_MANAGER_COMPOSE_FILE=docker-compose.prod.yml
AGENT_MANAGER_ENV_FILE=.env
EOF
chmod 600 "$MANAGER_ENV_FILE"

log "systemd unit"
cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=Laddr Agent Manager (dashboard agent add/delete)
Wants=network-online.target
After=network-online.target docker.service
Requires=docker.service

[Service]
Type=simple
User=$RUN_USER
Group=$RUN_GROUP
WorkingDirectory=$COMPOSE_DIR
EnvironmentFile=$MANAGER_ENV_FILE
ExecStart=$VENV_DIR/bin/python $COMPOSE_DIR/agent_manager.py
Restart=on-failure
RestartSec=3
NoNewPrivileges=yes
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
EOF
chmod 644 "$SERVICE_FILE"

systemctl daemon-reload
systemctl enable "$SERVICE_NAME" >/dev/null
systemctl restart "$SERVICE_NAME"

# Containers must reach the host port; external traffic stays blocked by the
# AWS security group and UFW. The shared token is still required.
if command -v ufw >/dev/null; then
    ufw allow from 172.16.0.0/12 to any port "$PORT" proto tcp >/dev/null 2>&1 || true
fi

sleep 2
systemctl --no-pager --lines=0 status "$SERVICE_NAME" || true
echo
echo "Agent Manager is listening on 0.0.0.0:${PORT} (token required)."
echo "Re-run this script after updating agent_manager.py."
