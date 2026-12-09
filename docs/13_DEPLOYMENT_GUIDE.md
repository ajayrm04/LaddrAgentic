# 13 — Deployment Guide

Laddr ships two Compose topologies in `my_agent_system/`: a development stack
(`docker-compose.yml`) and a production stack (`docker-compose.prod.yml`), plus
operational scripts in `my_agent_system/deploy/`. This guide describes how they
are wired.

## 1. Development stack

`my_agent_system/docker-compose.yml` services:

| Service | Image / build | Role |
|---------|---------------|------|
| `postgres` | `postgres:16-alpine` | Database |
| `redis` | `redis:7-alpine` | Message bus |
| `minio` | S3-compatible image | Object storage |
| `api` | `Dockerfile` | FastAPI server (`python -m laddr.api.main`) |
| `dashboard` | `../dashboard/Dockerfile.prod` | React UI served by nginx |
| `coordinator_worker` | `.` | Coordinator agent |
| `researcher_worker` | `.` | Researcher agent |
| `analyst_worker` | `.` | Analyst agent |
| `summarizer_worker` | `.` | Summarizer agent |

Key wiring:

- The API mounts the repo and `lib/laddr/src` read-only, plus
  `/var/run/docker.sock` for container log streaming.
- Workers run `python -m agents.<name>` and set `AGENT_NAME`.
- Each worker declares `deploy.replicas` driven by env vars
  (`COORDINATOR_SCALE`, `RESEARCHER_SCALE`, `ANALYST_SCALE`, `SUMMARIZER_SCALE`).
- `depends_on` health conditions gate the API on Redis and MinIO.

```bash
cd my_agent_system
docker compose up --build
# or
laddr run dev
```

## 2. Production stack

`my_agent_system/docker-compose.prod.yml` is intended for a single VM behind a
reverse proxy. It differs from dev by:

- Not publishing internal services publicly.
- Using production Dockerfiles.
- Injecting secrets from an `.env` file based on
  `.env.production.example`.
- Using Caddy (`deploy/Caddyfile`) as the public TLS terminator.

The documented flow (see `my_agent_system/DEPLOYMENT.md` and
`.env.production.example`):

1. Provision a VM and DNS record for `LADDR_DOMAIN`.
2. Run `deploy/preflight.sh` and `deploy/init-vm.sh`.
3. Copy the project and create `.env` from `.env.production.example`.
4. Fill every `CHANGE_ME` value; generate secrets with `openssl rand -hex 32`.
5. Run `deploy/deploy.sh`.
6. Validate with `deploy/healthcheck.sh`.

### Required production variables

```env
LADDR_DOMAIN=laddr.example.com
LADDR_DASH_USERS=admin:CHANGE_ME
LADDR_SESSION_SECRET=CHANGE_ME
LADDR_API_KEY=CHANGE_ME
DATABASE_URL=postgresql://laddr:CHANGE_ME@postgres:5432/laddr
DB_BACKEND=postgres
REDIS_URL=redis://redis:6379
QUEUE_BACKEND=redis
STORAGE_ENDPOINT=minio:9000
STORAGE_ACCESS_KEY=CHANGE_ME
STORAGE_SECRET_KEY=CHANGE_ME
STORAGE_BUCKET=laddr
GEMINI_API_KEY=CHANGE_ME
SERPER_API_KEY=CHANGE_ME
```

Optional: `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `GROQ_API_KEY`,
`RATE_LIMIT_*`, `RETENTION_*`, per-agent `LLM_BACKEND_<AGENT>`.

## 3. Reverse proxy and authentication

```mermaid
flowchart LR
    U[User browser] -- HTTPS --> Caddy[Caddy / nginx]
    Caddy -- static --> DASH[dashboard nginx :5173]
    Caddy -- /api,/ws --> API[api :8000]
    DASH -- auth_request --> API
    DASH -- X-API-Key --> API
    API --> PG[(Postgres)]
    API --> RD[(Redis)]
    API --> S3[(MinIO/S3)]
```

- The **dashboard nginx** proxies `/api` and `/ws` to the API and injects the
  `X-API-Key` server-side. The browser only holds an HttpOnly session cookie.
- `LADDR_COOKIE_SECURE=auto` follows `X-Forwarded-Proto`; set `true` behind TLS.
- `TRUST_PROXY_HEADERS=true` makes the rate limiter use the real client IP from
  the proxy.

## 4. Scaling

Workers are stateless and scale horizontally:

```bash
laddr scale researcher 3
# or
RESEARCHER_SCALE=3 docker compose up -d
```

The Redis consumer group (`{agent}_workers`) distributes tasks across replicas.
The API can be scaled behind a load balancer, but the in-process report compiler
and WebSocket streams assume a single API instance for live updates unless a
shared broker is used.

## 5. Health and readiness

- `GET /api/health` returns `200` when database and message bus are healthy,
  `503` otherwise, and includes component types and boolean checks.
- Container health checks use Redis `ping`, Postgres `pg_isready`, MinIO
  readiness, and a dashboard `/health` endpoint.
- `deploy/healthcheck.sh` automates post-deploy verification.

## 6. Data management

| Concern | Mechanism |
|---------|-----------|
| PostgreSQL data | Named volume `postgres_data` |
| MinIO data | Named volume `minio_data` |
| Backups | `deploy/backup.sh` |
| Restore | `deploy/restore.sh` |
| Updates | `deploy/update.sh` |
| Retention | `tools/retention.py` (manual, dry-run by default) |

Retention respects terminal statuses only, preserves reports and referenced
prompts, and runs per-category transactions.

## 7. Security checklist

- [ ] `LADDR_API_KEY` set to a random value, never shipped to the browser.
- [ ] `LADDR_SESSION_SECRET` set; rotating it invalidates sessions.
- [ ] Strong `LADDR_DASH_USERS` passwords.
- [ ] TLS terminated at the proxy; `LADDR_COOKIE_SECURE=true`.
- [ ] `API_CORS_ORIGINS` restricted to the public origin (no wildcard).
- [ ] Storage credentials rotated away from development defaults.
- [ ] Database not published to the internet.
- [ ] Rate limiting enabled.
- [ ] Docker socket access limited to the API container that needs it.

## 8. Operational limitations

- The demo production stack is single-VM oriented; it is not a Kubernetes
  manifest.
- Horizontal API scaling requires externalising WebSocket fan-out.
- The Kafka bus exists but is experimental and not part of the provided
  deployment.
- Log streaming depends on the Docker socket and therefore on Docker as the
  runtime.

## 9. Rollback

`deploy/restore.sh` restores the database backup; `deploy/update.sh` is the
forward path. Because images are built locally, keep the previous image tags to
roll back containers quickly.

## Related documents

- [11 — Dataset & Configuration](11_DATASET_AND_CONFIGURATION.md)
- [12 — Setup & Installation](12_SETUP_AND_INSTALLATION.md)
- [14 — Testing & Quality Assurance](14_TESTING_AND_QUALITY_ASSURANCE.md)
