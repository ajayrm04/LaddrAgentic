# Deploying Laddr on a single VM

This guide takes a **fresh Ubuntu VM** to a running, TLS-terminated Laddr stack.
It is provider-independent: any VM with a public IPv4 address and a DNS record
works.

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
* PostgreSQL, Redis, MinIO, the API and the dashboard are reachable only on
  internal Docker networks.
* Docker access for the Logs page is mediated by a read-only socket proxy.

---

## A. Requirements and what gets deployed

| Item | Minimum | Notes |
|---|---|---|
| OS | Ubuntu 24.04 LTS (22.04 works) | Debian is supported by `init-vm.sh` too |
| CPU / RAM | 4 vCPU / 8 GB | 16 GB if you raise worker replicas |
| Disk | 40 GB SSD | Postgres + MinIO + images |
| Software | Docker Engine 24+ with Compose v2 | Installed by `deploy/init-vm.sh` |
| Network | Public IPv4 + DNS A record | Caddy obtains Let's Encrypt TLS |
| Outbound | 80/443 + provider APIs | LLM/search providers, package and image pulls |

Cloud firewall / security group: allow **22, 80, 443** only.

Services started by `docker-compose.prod.yml`:

| Service | Purpose | Published |
|---|---|---|
| `caddy` | TLS edge proxy | 80, 443 |
| `dashboard` | React build served by nginx + auth proxy | no |
| `api` | FastAPI backend | no (8000 internal) |
| `coordinator_worker` | coordinator agent | no |
| `researcher_worker` | research agent | no |
| `analyst_worker` | analysis agent | no |
| `summarizer_worker` | summarisation agent | no |
| `postgres` | database | no |
| `redis` | queue/cache | no |
| `minio` (`pgsty/silo`) | S3-compatible object storage | no |
| `docker-proxy` | read-only Docker API for container logs | no |

Worker counts come from `COORDINATOR_SCALE`, `RESEARCHER_SCALE`,
`ANALYST_SCALE`, `SUMMARIZER_SCALE` (default `1`).

---

## B. Provision the VM

### B.1 DNS and firewall

1. Create an **A record** (and AAAA if you have IPv6) for your domain pointing
   at the VM's public IP.
2. Allow inbound **22/tcp, 80/tcp, 443/tcp** (and 443/udp for HTTP/3) in the
   cloud firewall.

DNS must resolve **before** the stack starts, otherwise Caddy cannot obtain a
certificate. Verify from your laptop:

```bash
dig +short YOUR_DOMAIN
```

### B.2 Clone the repository

`git` may not be installed on a minimal image:

```bash
sudo apt-get update && sudo apt-get install -y git
sudo mkdir -p /opt/laddr
sudo chown "$USER" /opt/laddr
git clone <your-repo-url> /opt/laddr
cd /opt/laddr
```

If the checkout came from Windows and the scripts have CRLF line endings, fix
them once. The repository currently stores the deploy scripts without the
executable bit, so this step is **required**:

```bash
sed -i 's/\r$//' my_agent_system/deploy/*.sh
chmod +x my_agent_system/deploy/*.sh
```

If you ever forget the `chmod`, invoke scripts explicitly with `bash`, e.g.
`bash deploy/deploy.sh`.

### B.3 Run the host bootstrap

```bash
cd /opt/laddr
sudo ./my_agent_system/deploy/init-vm.sh
# If the exec bit is missing: sudo bash my_agent_system/deploy/init-vm.sh
```

The script is idempotent and performs:

* installs Docker Engine, Buildx and the Compose plugin from Docker's apt repo;
* enables and starts the Docker service;
* adds your user to the `docker` group (log out/in or run `newgrp docker`);
* writes `/etc/docker/daemon.json` with 10 MB × 3 container log rotation
  (only if the file does not already exist);
* configures UFW: deny incoming by default, allow SSH (`SSH_PORT`, default 22),
  HTTP and HTTPS;
* creates `/opt/laddr` and `/var/backups/laddr` (mode 700).

Override the SSH port if needed:

```bash
sudo SSH_PORT=2222 ./my_agent_system/deploy/init-vm.sh
```

> Docker publishes container ports through its own iptables rules, which can
> bypass UFW. That is acceptable here because **only Caddy** publishes ports;
> never add `ports:` to the database, Redis, MinIO, API or dashboard services.

---

## C. Configure secrets

```bash
cd /opt/laddr/my_agent_system
cp .env.production.example .env
chmod 600 .env
```

Generate secrets (run each command separately; keep the values):

```bash
openssl rand -hex 32      # LADDR_API_KEY
openssl rand -hex 32      # LADDR_SESSION_SECRET
openssl rand -base64 24   # dashboard password (use in LADDR_DASH_USERS)
openssl rand -hex 24      # POSTGRES_PASSWORD
openssl rand -hex 24      # STORAGE_ACCESS_KEY
openssl rand -hex 24      # STORAGE_SECRET_KEY
```

Edit `.env` and set at minimum:

* `LADDR_DOMAIN` — your real DNS name (not `example.com`);
* `LADDR_DASH_USERS=admin:<generated password>` (comma-separate multiple users);
* `LADDR_SESSION_SECRET` and `LADDR_API_KEY` — two **different** random values;
* `POSTGRES_PASSWORD` — and embed the **same** value in `DATABASE_URL`
  (`postgresql://laddr:<password>@postgres:5432/laddr`). If the password
  contains URL-special characters, percent-encode it in the URL only;
* `STORAGE_ACCESS_KEY` / `STORAGE_SECRET_KEY` — MinIO root credentials;
* `GEMINI_API_KEY` — required for real agent runs;
* `SERPER_API_KEY` — required by the researcher's `web_search` tool;
* `API_CORS_ORIGINS=https://<your-domain>`.

Optional provider keys (`GROQ_API_KEY`, `OPENAI_API_KEY`,
`OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY`, …) unlock those providers in the
Playground model selector. Adding a key later requires a stack recreate
(`./deploy/deploy.sh` or `docker compose up -d`), not just `restart`.

### C.1 Environment checklist

| Variable | Required | Default / notes |
|---|---|---|
| `LADDR_DOMAIN` | yes | Public DNS name served by Caddy |
| `LADDR_DASH_USERS` | yes | `user:password[,user:password]`, server-side only |
| `LADDR_SESSION_SECRET` | yes | ≥ 32 chars, independent from the API key |
| `LADDR_API_KEY` | yes | ≥ 32 chars, injected by dashboard nginx |
| `LADDR_COOKIE_SECURE` | no | `auto` (follow `X-Forwarded-Proto`), `true`, `false` |
| `LADDR_SESSION_TTL_HOURS` | no | `168` (7 days) |
| `API_CORS_ORIGINS` | recommended | `https://<domain>`; same-origin dashboard works without it |
| `POSTGRES_USER` | no | `laddr` |
| `POSTGRES_PASSWORD` | yes | Strong, also initialises the DB container |
| `POSTGRES_DB` | no | `laddr` |
| `DATABASE_URL` | yes | `postgresql://…@postgres:5432/laddr` |
| `DB_BACKEND` | no | `postgres` (compose sets it explicitly) |
| `REDIS_URL` | no | `redis://redis:6379` |
| `QUEUE_BACKEND` | no | `redis` (compose sets it explicitly) |
| `STORAGE_ENDPOINT` | no | `minio:9000` |
| `STORAGE_ACCESS_KEY` | yes | Strong |
| `STORAGE_SECRET_KEY` | yes | Strong |
| `STORAGE_SECURE` | no | `false` (internal network, no TLS) |
| `STORAGE_BUCKET` | no | `laddr` |
| `ENABLE_LARGE_RESPONSE_STORAGE` | no | `true` |
| `STORAGE_THRESHOLD_KB` | no | `100` |
| `API_HOST` / `API_PORT` | no | `0.0.0.0` / `8000` |
| `TRUST_PROXY_HEADERS` | no | `true` (API is not published) |
| `RATE_LIMIT_ENABLED` | no | `true` |
| `RATE_LIMIT_REQUESTS` | no | `30` per window per client |
| `RATE_LIMIT_WINDOW_SECONDS` | no | `60` |
| `GEMINI_API_KEY` | yes | Agent LLM provider |
| `SERPER_API_KEY` | yes for research | Web search tool |
| `LLM_BACKEND_<AGENT>` / `LLM_MODEL_<AGENT>` | no | Per-agent defaults; Playground can override per run |
| `COORDINATOR_SCALE` … `SUMMARIZER_SCALE` | no | Worker replicas, default `1` |
| `RETENTION_TRACE_DAYS` | no | `30` |
| `RETENTION_BATCH_DAYS` | no | `90` |
| `RETENTION_PROMPT_DAYS` | no | `90` |

### C.2 Validate before starting

```bash
cd /opt/laddr/my_agent_system
./deploy/preflight.sh
```

It fails on missing/invalid values, placeholders (`CHANGE_ME`, `example.com`),
short secrets, `admin:admin`, `laddr_password`, `minioadmin123`, a non-Postgres
`DATABASE_URL`, inconsistent DB credentials, and invalid compose syntax. It
prints only key names and `[ok]/[warn]/[FAIL]` — never secret values.

---

## D. Deploy

```bash
cd /opt/laddr/my_agent_system
./deploy/deploy.sh
```

`deploy.sh` runs: Docker daemon check → preflight → image build → `up -d` →
container/API/dashboard health checks. On failure it prints recent API and
dashboard logs and exits non-zero.

Equivalent manual sequence (if you prefer to see each step):

```bash
docker info
./deploy/preflight.sh
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml up -d --remove-orphans
./deploy/healthcheck.sh
```

The first build takes several minutes (Python dependencies + Vite build).
Caddy obtains a Let's Encrypt certificate automatically once DNS resolves.

### D.1 Verify

```bash
# Inside the stack (no public dependency)
./deploy/healthcheck.sh

# Public endpoint + auth enforcement
CHECK_PUBLIC=1 ./deploy/healthcheck.sh

# Manual checks
curl -f "https://<domain>/api/health"
curl -s -o /dev/null -w '%{http_code}\n' "https://<domain>/api/jobs"   # 401
docker compose -f docker-compose.prod.yml ps --format 'table {{.Name}}\t{{.Ports}}'
```

The last command must show published ports **only** for `caddy`.

`/api/health` returns:

* `200` when the database and message bus respond;
* `503` with `checks.<component>.ok = false` otherwise.

It exposes only component types and boolean results — no credentials.

### D.2 First login

Open `https://<domain>/` and sign in with `LADDR_DASH_USERS`.

To change the password: edit `.env`, then recreate the affected containers:

```bash
docker compose -f docker-compose.prod.yml up -d
```

(Sessions remain valid until they expire or `LADDR_SESSION_SECRET` is rotated.)

---

## E. Operations

### E.1 Logs and status

```bash
cd /opt/laddr/my_agent_system
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f --tail=200 api
docker compose -f docker-compose.prod.yml logs -f --tail=200 dashboard
docker compose -f docker-compose.prod.yml exec dashboard nginx -t
docker compose -f docker-compose.prod.yml exec api python -c "import laddr; print(laddr.__file__)"
```

Container logs are rotated by the Docker daemon (10 MB × 3) when
`init-vm.sh` created `/etc/docker/daemon.json`. The application does not log
database URLs or secrets.

### E.2 Backups

```bash
sudo mkdir -p /var/backups/laddr
sudo chown "$USER" /var/backups/laddr
./deploy/backup.sh
```

Produces:

* `laddr-db-<UTC>.dump` — PostgreSQL custom-format dump;
* `laddr-objects-<UTC>.tar.gz` — MinIO volume archive;
* `laddr-<UTC>.sha256` — checksum.

Retention is 14 days by default (`RETENTION_DAYS`) and the newest file set is
always kept. Override the destination with `BACKUP_DIR=...`.

Nightly cron (03:15 UTC):

```bash
crontab -e
15 3 * * * BACKUP_DIR=/var/backups/laddr /opt/laddr/my_agent_system/deploy/backup.sh >> /var/log/laddr-backup.log 2>&1
```

Backups live on the same VM. **Copy them off the box** (object storage, another
host) — a backup on a failed disk is not a backup.

### E.3 Restore (test this before you need it)

```bash
cd /opt/laddr/my_agent_system
./deploy/restore.sh /var/backups/laddr/laddr-db-<UTC>.dump
```

The script stops application containers, restores the dump and the matching
object archive, then restarts the stack. It is **destructive** and asks for
confirmation. Always take a fresh backup first. Test restores in a separate VM
or throwaway compose project.

### E.4 Data retention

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

### E.5 Monitoring

Point an uptime monitor at `https://<domain>/api/health` (keyword
`"status":"ok"`, 60 s interval). `./deploy/healthcheck.sh` is suitable for a
cron watchdog or a post-deploy gate; `CHECK_PUBLIC=1` also asserts that
unauthenticated API calls return `401`.

Recommended external alerts: disk > 80 %, VM unreachable, `/api/health` not
`200`, Caddy certificate expiry.

### E.6 Managing agents from the dashboard

The hosted dashboard's **Agents** page can add and delete agents. This uses a
small host-side helper, `agent_manager.py`, which runs outside the Docker
stack and operates on the production Compose file:

```bash
cd /opt/laddr/my_agent_system
sudo ./deploy/install-agent-manager.sh
```

The installer creates a virtualenv outside the checkout
(`/opt/laddr-manager/venv`), generates a shared `AGENT_MANAGER_TOKEN`, stores
the systemd environment in `/etc/laddr/agent-manager.env`, and enables
`laddr-agent-manager`. The dashboard reaches it through the authenticated
`/agent-manager/` nginx route. Port 8765 is not exposed publicly, and every
request must carry the token nginx injects after validating the session.

```bash
systemctl status laddr-agent-manager --no-pager
sudo systemctl restart laddr-agent-manager   # after pulling agent_manager.py
```

Adding agents rebuilds the shared API image and starts only the new worker, so
the dashboard is not interrupted. Adding or deleting an agent rewrites
`laddr.yml`, `docker-compose.prod.yml`, and a file under `agents/`, which makes
the git checkout dirty. Commit or stash those changes before
`./deploy/update.sh` (it refuses a dirty tree), or deploy the current checkout
with `SKIP_PULL=1 ./deploy/update.sh`.

---

## F. Updates and rollback

### F.1 Update

```bash
cd /opt/laddr/my_agent_system
./deploy/update.sh
```

`update.sh` refuses to run on a dirty git tree, pulls with `--ff-only`, takes a
backup (unless `SKIP_BACKUP=1`), runs preflight, builds, recreates containers,
verifies health, and prunes dangling images. The previous images remain on the
host unless pruned.

Skip the git pull to deploy the current checkout:

```bash
SKIP_PULL=1 ./deploy/update.sh
```

Schema changes are applied automatically (`create_all` on startup). Take a
backup first if the release touches models.

### F.2 Rollback

```bash
cd /opt/laddr
git log --oneline -10
git checkout <previous-good-commit>
cd my_agent_system
./deploy/deploy.sh
```

If data was migrated incompatibly, restore the pre-update dump with
`deploy/restore.sh`. Do not use `git reset --hard` or delete Docker volumes.

---

## G. Security notes, limitations and troubleshooting

### G.1 Security properties

| Topic | Behaviour |
|---|---|
| Public surface | Only Caddy publishes 80/443; every other service is internal |
| Browser credentials | HttpOnly session cookie; API key never enters the JS bundle |
| API key injection | dashboard nginx overwrites `X-API-Key` server-side |
| Secret storage | `.env` mode 600, never committed; preflight rejects placeholders |
| Logging | DB URLs/passwords are redacted; backup dumps run over the local socket |
| Docker socket | API talks to `tecnativa/docker-socket-proxy` (read-only, containers + logs only) |
| Agent Manager | Host-side systemd service; reachable only through the authenticated nginx route with a server-injected token |
| Rate limits | `POST /api/jobs`, `/api/prompts`, `/api/agents/{name}/batch`, `/api/batches/{id}/add-tasks` are limited per client IP (`429` + `Retry-After`) |
| Transport | TLS terminated by Caddy; HTTP redirects to HTTPS |
| Sessions | HMAC-signed, HttpOnly, SameSite=Lax, Secure=auto; 7-day default TTL |
| Public share links | `/api/reports/shared/*` is read-only without a session (token is the capability) |

Rotate `LADDR_API_KEY` by updating `.env` and recreating `api` + `dashboard`.
Rotate `LADDR_SESSION_SECRET` to invalidate every session.

### G.2 Known limitations

* **Single VM, no HA.** Postgres, Redis and MinIO use local Docker volumes; a
  host failure takes the stack down. Scale vertically or move to managed
  services for HA.
* **Local backups only.** `backup.sh` writes to the VM; off-box replication is
  an operator responsibility.
* **Schema management is `create_all`.** There are no migrations; large model
  changes should be reviewed before updating.
* **TLS requires public DNS.** Without a resolvable domain Caddy cannot issue a
  certificate. For private testing, use `LADDR_DOMAIN=localhost` (Caddy
  internal CA) or add a hosts entry.
* **External providers are runtime dependencies.** Gemini/Serper (and any
  optional provider) are not exercised by the build; a missing or exhausted key
  surfaces at run time. The dashboard's provider page shows configured keys.
* **MinIO console is not published.** Use `docker compose exec minio mc ...`
  or temporarily add a `127.0.0.1:9001:9001` mapping over SSH.
* **The Logs page depends on the socket proxy.** If `docker-proxy` is down,
  container listing/log streaming fails while the rest of the app keeps working.
* **No built-in metrics/tracing backend.** `/api/health` and logs are the
  supported signals; add an external monitor/agent if needed.
* **Worker replicas use Compose `deploy.replicas`.** Requires a recent Compose
  v2 (`docker compose version`); each worker needs ~1 GB RAM.
* **No CI/CD pipeline.** Updates are `git pull` + `update.sh`.

### G.3 Troubleshooting

| Symptom | Check |
|---|---|
| `permission denied` on `docker` | Log out/in after `init-vm.sh`, or `newgrp docker` |
| Preflight says compose invalid | Usually a missing `POSTGRES_PASSWORD`, `STORAGE_*`, `LADDR_API_KEY` or `LADDR_DOMAIN` |
| Preflight says `DATABASE_URL` mismatch | Password in `DATABASE_URL` must match `POSTGRES_PASSWORD` (URL-encoded if needed) |
| Login page returns 503 | `LADDR_DASH_USERS` not set / containers not recreated |
| Every API call returns 401 | `LADDR_API_KEY` differs between `api` and `dashboard` |
| WebSocket disconnects immediately | Session expired or API-key mismatch; check `docker compose logs dashboard` |
| `502` from Caddy | `dashboard` unhealthy: `docker compose logs dashboard` |
| Health `503` | Inspect `checks` in the response; usually Postgres/Redis/MinIO not ready |
| Certificate not issued | DNS not pointing at the VM, or 80/443 blocked |
| Health check reports a container `missing` | `docker compose ps`; a worker may have exited (check its logs) |
| Model selector says "key not configured" | Add the provider key to `.env` and recreate (`up -d`), not just `restart` |
| OpenRouter returns "not a valid model ID" | Use fully-qualified IDs (`openai/gpt-4o-mini`) |
| Scripts fail with `\r` errors | `sed -i 's/\r$//' deploy/*.sh` (Windows checkout) |

### G.4 Choosing a model per run

The Playground has a **Model** selector. It sends `llm_backend` / `llm_model`
with a single run, so no container restart is needed when switching models.

* Only providers whose key is present in `.env` can be selected. `Settings →
  LLM Providers` shows which ones are configured.
* Available presets: Gemini (`gemini-2.5-flash`), Groq
  (`qwen/qwen3.8-27b`), OpenAI (`gpt-4o-mini`) and OpenRouter
  (`openai/gpt-4o-mini`). The model field also accepts a custom ID.
* Adding a new provider key requires **one** recreate:
  `docker compose -f docker-compose.prod.yml up -d` (a plain `restart` keeps
  the old environment).
* To use OpenRouter through the OpenAI provider, set
  `OPENAI_API_KEY=sk-or-v1-...` and
  `OPENAI_BASE_URL=https://openrouter.ai/api/v1`; then use OpenRouter model IDs
  such as `openai/gpt-4o-mini`. Alternatively set `OPENROUTER_API_KEY` and pick
  the **OpenRouter** provider.
* Per-agent defaults in `.env` (`LLM_BACKEND_<AGENT>` /
  `LLM_MODEL_<AGENT>`) still apply when the selector is left on "Server
  default".
