# Deploying Laddr on a single VM

Production topology:

```
                       ┌──────────────────────────────────────────────┐
  Internet ── 80/443 ──►  caddy  ──►  dashboard (nginx)  ──►  api:8000 │
                       │                   │  ▲                     │
                       │        session    │  │  X-API-Key (server) │
                       │        cookie     │  │                     │
                       │                   ▼  │                     │
                       │            /api/auth/verify                │
                       │                                            │
                       │   postgres   redis   minio   workers       │
                       └──────────────────────────────────────────────┘
```

* Only **Caddy** publishes ports (80/443).
* The browser holds an **HttpOnly session cookie**. It never receives the
  backend API key.
* `dashboard` nginx validates the cookie with `auth_request` and only then
  injects `X-API-Key` when proxying to the API.
* The API image contains the custom framework from `lib/laddr/src`.

---

## 1. Requirements

* Ubuntu 24.04 LTS (or similar), **4 vCPU / 8 GB RAM / 40 GB+ SSD**.
* Docker Engine 24+ with the Compose plugin.
* A DNS A record pointing your domain at the VM.
* Outbound internet access (LLM providers, package pulls, ACME).

Cloud firewall: allow **22, 80, 443** only.

---

## 2. Install Docker

```bash
sudo apt update && sudo apt install -y ca-certificates curl gnupg
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER"   # log out and back in
```

---

## 3. Get the code and configure secrets

```bash
sudo mkdir -p /opt/laddr && sudo chown "$USER" /opt/laddr
git clone <your-repo-url> /opt/laddr
cd /opt/laddr/my_agent_system

cp .env.production.example .env
chmod 600 .env
```

Fill in `.env` (never commit it):

```bash
# generate secrets
openssl rand -hex 32   # LADDR_API_KEY
openssl rand -hex 32   # LADDR_SESSION_SECRET
openssl rand -base64 24  # dashboard password
openssl rand -hex 24   # POSTGRES_PASSWORD
openssl rand -hex 24   # STORAGE_ACCESS_KEY / STORAGE_SECRET_KEY
```

Set `LADDR_DOMAIN`, `LADDR_DASH_USERS=admin:<password>`, `DATABASE_URL`
(must embed the same `POSTGRES_PASSWORD`), and `API_CORS_ORIGINS=https://<domain>`.

Run the preflight check:

```bash
./deploy/preflight.sh
```

It fails on placeholders, short secrets, `admin:admin`, `laddr_password`,
`minioadmin123`, and invalid compose syntax. It never prints secret values.

---

## 4. Build and start

```bash
cd /opt/laddr/my_agent_system
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f api
```

First build takes several minutes (Python dependencies + Vite build).
Caddy obtains a Let's Encrypt certificate automatically once DNS resolves.

Verify:

```bash
curl -f https://<domain>/api/health
curl -s -o /dev/null -w '%{http_code}\n' https://<domain>/api/jobs   # 401 without a session
docker compose -f docker-compose.prod.yml ps --format 'table {{.Name}}\t{{.Ports}}'
```

The last command must show published ports **only** for `caddy`.

---

## 5. First login

Open `https://<domain>/`, sign in with `LADDR_DASH_USERS`.
Change the password by editing `.env` and restarting `api` (sessions remain
valid until they expire or `LADDR_SESSION_SECRET` is rotated).

---

## 6. Backups

```bash
sudo mkdir -p /var/backups/laddr
sudo chown "$USER" /var/backups/laddr
./deploy/backup.sh
```

Produces `laddr-db-<UTC>.dump` (PostgreSQL custom format) and
`laddr-objects-<UTC>.tar.gz` (MinIO volume), plus a checksum file.
Retention is 14 days by default and the newest file is always kept.

Nightly cron:

```bash
crontab -e
# 03:15 UTC daily
15 3 * * * BACKUP_DIR=/var/backups/laddr /opt/laddr/my_agent_system/deploy/backup.sh >> /var/log/laddr-backup.log 2>&1
```

### Restore (test this before you need it)

```bash
cd /opt/laddr/my_agent_system
./deploy/restore.sh /var/backups/laddr/laddr-db-<UTC>.dump
```

The script stops application containers, restores the dump, restores the
matching object archive, then restarts everything. Always take a fresh backup
first.

Test restores in a separate environment (a second VM or a throwaway compose
project) — a backup you have never restored is not a backup.

---

## 7. Data retention

Dry run (default):

```bash
docker compose -f docker-compose.prod.yml exec api python -m tools.retention
```

Apply:

```bash
docker compose -f docker-compose.prod.yml exec api python -m tools.retention --apply
```

Windows are configured by `RETENTION_TRACE_DAYS`, `RETENTION_BATCH_DAYS`,
`RETENTION_PROMPT_DAYS`. Only terminal rows are removed, prompt executions
referenced by reports are kept, and orphaned blackboard rows are cleaned up.
Nothing runs automatically at startup.

---

## 8. Monitoring

`/api/health` is intentionally unauthenticated and returns:

* `200` when the database and message bus respond;
* `503` with `checks.<component>.ok = false` otherwise.

It exposes only component types and boolean results — no credentials.

```bash
curl -f https://<domain>/api/health
```

Uptime Kuma: add an HTTP(s) monitor for `https://<domain>/api/health`,
keyword `"status":"ok"`, 60s interval.

---

## 9. Updating

```bash
cd /opt/laddr
git pull
cd my_agent_system
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml up -d
docker image prune -f
```

Schema changes are applied automatically (`create_all` on startup). Take a
backup first if the release touches models.

---

## 10. Operational notes

| Topic | Detail |
|---|---|
| Internal ports | Postgres, Redis, MinIO, API and dashboard are **not** published. Reach the MinIO console with `ssh -L 9001:localhost:9001` after adding a temporary `127.0.0.1:9001:9001` mapping, or use `docker compose exec`. |
| Docker socket | The API talks to `docker-socket-proxy` (read-only, containers+logs only), never the host socket. |
| Rate limits | `POST /api/jobs`, `/api/prompts`, `/api/agents/{name}/batch`, `/api/batches/{id}/add-tasks` are limited per client IP (`RATE_LIMIT_*`). Exceeding returns `429` + `Retry-After`. |
| LLM quota | Provider 429/5xx responses are retried up to 3 times with backoff, then surfaced as a clear "quota exceeded" message. |
| Sessions | 7 days by default (`LADDR_SESSION_TTL_HOURS`). Rotating `LADDR_SESSION_SECRET` invalidates all sessions. |
| Public share links | `/api/reports/shared/*` is readable without a session (the token is the capability) but not writable. |
| Logs page | Requires the socket proxy; it can list containers and stream logs only. |

### Choosing a model per run

The Playground has a **Model** selector. It sends `llm_backend` / `llm_model`
with a single run, so no container restart is needed when switching models.

- Only providers whose key is present in `.env` can be selected. `Settings →
  LLM Providers` shows which ones are configured.
- Available presets: Gemini (`gemini-2.5-flash`), Groq
  (`qwen/qwen3.8-27b`), OpenAI (`gpt-4o-mini`) and OpenRouter
  (`openai/gpt-4o-mini`). The model field also accepts a custom ID.
- Adding a new provider key requires **one** recreate:
  `docker compose -f docker-compose.prod.yml up -d` (a plain `restart` keeps
  the old environment).
- To use OpenRouter through the OpenAI provider, set
  `OPENAI_API_KEY=sk-or-v1-...` and
  `OPENAI_BASE_URL=https://openrouter.ai/api/v1`; then use OpenRouter model IDs
  such as `openai/gpt-4o-mini`. Alternatively set `OPENROUTER_API_KEY` and pick
  the **OpenRouter** provider.
- Per-agent defaults in `.env` (`LLM_BACKEND_<AGENT>` /
  `LLM_MODEL_<AGENT>`) still apply when the selector is left on "Server
  default".

---

## 11. Troubleshooting

| Symptom | Check |
|---|---|
| Login page returns 503 | `LADDR_DASH_USERS` not set / container not restarted |
| Every API call returns 401 | `LADDR_API_KEY` differs between `api` and `dashboard` containers |
| WebSocket disconnects immediately | Session expired, or `LADDR_API_KEY` mismatch; check `docker compose logs dashboard` |
| `502` from Caddy | `dashboard` unhealthy: `docker compose logs dashboard` |
| Health `503` | Inspect `checks` in the response; usually Postgres/Redis/MinIO not ready |
| Certificate not issued | DNS not pointing at the VM, or 80/443 blocked |
| Model selector says "key not configured" | Add the provider key to `.env` and recreate the stack (`up -d`), not just `restart` |
| OpenRouter returns "not a valid model ID" | Use fully-qualified IDs (`openai/gpt-4o-mini`), not bare OpenAI names |

Useful commands:

```bash
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f --tail=200 api
docker compose -f docker-compose.prod.yml exec dashboard nginx -t
docker compose -f docker-compose.prod.yml exec api python -c "import laddr; print(laddr.__file__)"
```
