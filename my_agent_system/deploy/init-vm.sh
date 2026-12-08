#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Provision a fresh Ubuntu/Debian VM for Laddr.
#
#   sudo ./deploy/init-vm.sh
#
# Installs Docker Engine + Compose plugin, enables the daemon, configures UFW
# (SSH + 80/443 only), sets conservative container log rotation, and creates
# the deploy/backup directories. Idempotent: safe to re-run.
#
# Environment:
#   SSH_PORT     SSH port to keep open (default: 22)
#   TARGET_USER  user to add to the docker group (default: $SUDO_USER)
#
# Run this BEFORE filling in .env and BEFORE deploy.sh.
# ---------------------------------------------------------------------------
set -Eeuo pipefail

SSH_PORT="${SSH_PORT:-22}"
TARGET_USER="${TARGET_USER:-${SUDO_USER:-}}"

log() { printf '\n==> %s\n' "$*"; }
die() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "run this script with sudo"

[ -r /etc/os-release ] || die "cannot read /etc/os-release"
# shellcheck disable=SC1091
. /etc/os-release
case "${ID:-}" in
    ubuntu) DOCKER_REPO_DISTRO="ubuntu" ;;
    debian) DOCKER_REPO_DISTRO="debian" ;;
    *) die "unsupported distribution '${ID:-unknown}' (Ubuntu/Debian expected)" ;;
esac
CODENAME="${VERSION_CODENAME:-}"
[ -n "$CODENAME" ] || die "VERSION_CODENAME is missing from /etc/os-release"

export DEBIAN_FRONTEND=noninteractive

log "Installing base packages"
apt-get update -qq
apt-get install -y -qq ca-certificates curl gnupg git ufw jq >/dev/null

log "Adding Docker apt repository"
install -m 0755 -d /etc/apt/keyrings
if [ ! -f /etc/apt/keyrings/docker.gpg ]; then
    curl -fsSL "https://download.docker.com/linux/${DOCKER_REPO_DISTRO}/gpg" \
        | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    chmod a+r /etc/apt/keyrings/docker.gpg
fi
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/${DOCKER_REPO_DISTRO} ${CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list

log "Installing Docker Engine and Compose plugin"
apt-get update -qq
apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin >/dev/null
systemctl enable --now docker

log "Configuring container log rotation"
if [ ! -f /etc/docker/daemon.json ]; then
    cat > /etc/docker/daemon.json <<'JSON'
{
  "log-driver": "json-file",
  "log-opts": {
    "max-size": "10m",
    "max-file": "3"
  }
}
JSON
    systemctl restart docker
else
    printf '  /etc/docker/daemon.json already exists; left unchanged\n'
fi

if [ -n "$TARGET_USER" ] && [ "$TARGET_USER" != "root" ]; then
    if id "$TARGET_USER" >/dev/null 2>&1; then
        log "Adding $TARGET_USER to the docker group"
        usermod -aG docker "$TARGET_USER"
        printf '  Log out and back in (or run: newgrp docker) to use docker without sudo.\n'
    else
        printf '  WARNING: user %s does not exist; skipped docker group\n' "$TARGET_USER"
    fi
fi

log "Configuring firewall"
ufw allow "$SSH_PORT"/tcp >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw allow 443/udp >/dev/null
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
if ufw status | grep -q "Status: active"; then
    printf '  UFW already active; rules updated\n'
else
    ufw --force enable >/dev/null
    printf '  UFW enabled (SSH %s, HTTP/HTTPS)\n' "$SSH_PORT"
fi

log "Creating directories"
mkdir -p /opt/laddr /var/backups/laddr
chmod 700 /var/backups/laddr
if [ -n "$TARGET_USER" ] && [ "$TARGET_USER" != "root" ] && id "$TARGET_USER" >/dev/null 2>&1; then
    chown "$TARGET_USER":"$TARGET_USER" /opt/laddr /var/backups/laddr 2>/dev/null || true
fi

log "Versions"
docker --version
docker compose version

log "Host ready"
cat <<EOF

Next steps (as $([ -n "$TARGET_USER" ] && echo "$TARGET_USER" || echo '<deploy user>')):

  git clone <your-repo-url> /opt/laddr
  cd /opt/laddr/my_agent_system
  cp .env.production.example .env
  chmod 600 .env
  # edit .env: LADDR_DOMAIN, LADDR_DASH_USERS, and all CHANGE_ME secrets
  ./deploy/deploy.sh

EOF
