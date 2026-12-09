# 11 — Dataset & Configuration

Laddr has no training dataset. The "data" it manages is **runtime state**:
jobs, prompts, batches, traces, memory, blackboards, graphs, reports and
artifacts. This document describes that data model and the configuration system
that controls where it lives.

## 1. Configuration model

Configuration is environment-first. `LaddrConfig`
(`lib/laddr/src/laddr/core/config.py`) is a `pydantic-settings` `BaseSettings`
model that reads variables from the process environment and the project `.env`.
The CLI and API instantiate it at startup.

There are three configuration scopes:

| Scope | Mechanism |
|-------|-----------|
| Global runtime | `LaddrConfig` fields (env vars) |
| Per-agent | `AgentConfig` plus `LLM_BACKEND_<AGENT>` / `LLM_MODEL_<AGENT>` |
| Per-run | private `_llm_backend` / `_llm_model` task keys |

Project scaffolding also writes `laddr.yml`, a manifest consumed by the CLI and
the demo's `agent_manager.py`.

## 2. Environment variables

### Backends

| Variable | Default | Purpose |
|----------|---------|---------|
| `QUEUE_BACKEND` | `redis` (smart-defaults to `memory` when neither `QUEUE_BACKEND` nor `REDIS_URL` is set) | `redis`, `memory`, `kafka` |
| `DB_BACKEND` | `sqlite` | `sqlite`, `postgres` |
| `LLM_BACKEND` | `noop` | Global LLM provider |
| `LLM_MODEL` | unset | Global model |
| `OPENAI_BASE_URL` | unset | OpenAI-compatible gateway |
| `CACHE_BACKEND` | `inmemory` | `inmemory`, `redis` |
| `DATABASE_URL` | `sqlite:///./laddr.db` | SQLAlchemy URL |
| `REDIS_URL` | `redis://localhost:6379` | Bus/cache/rate-limit |
| `KAFKA_BOOTSTRAP` | unset | Kafka brokers |
| `STORAGE_ENDPOINT` | MinIO default | S3-compatible endpoint |
| `STORAGE_ACCESS_KEY` | placeholder | Access key |
| `STORAGE_SECRET_KEY` | placeholder | Secret key |
| `STORAGE_SECURE` | `false` | TLS for storage |
| `STORAGE_REGION` | unset | S3 region |
| `STORAGE_BUCKET` | `laddr` | Artifact bucket |
| `ENABLE_LARGE_RESPONSE_STORAGE` | `true` | Offload large bus payloads |
| `STORAGE_THRESHOLD_KB` | `100` | Offload threshold |

### Runtime

| Variable | Default | Purpose |
|----------|---------|---------|
| `ENABLE_TRACING` | `true` | Internal DB tracing |
| `ENABLE_METRICS` | `true` | Metrics collection |
| `LANGFUSE_ENABLED` | `true` | Enable Langfuse when keys exist |
| `ENABLE_INLINE_WORKERS` | `true` | Start workers in-process |
| `AGENT_NAME` | unset | Worker's agent identity |
| `WORKER_CONCURRENCY` | `1` | Tasks per worker |
| `HAS_COORDINATOR` | `false` | Coordinator mode hint |
| `COORDINATOR_AGENT` | `coordinator` | Coordinator name |
| `BLOCKING_DELEGATION` | `true` | Blocking vs. pause/resume delegation |
| `API_HOST` / `API_PORT` | `0.0.0.0` / `8000` | API bind |
| `API_CORS_ORIGINS` | localhost | Allowed origins |
| `DASHBOARD_URL` | localhost:5173 | Dashboard URL |

### Security

| Variable | Purpose |
|----------|---------|
| `LADDR_API_KEY` | API key required when set |
| `LADDR_DASH_USERS` | `user:password,user2:password2` |
| `LADDR_SESSION_SECRET` | HMAC signing secret |
| `LADDR_SESSION_TTL_HOURS` | Session lifetime (default 168) |
| `LADDR_COOKIE_SECURE` | `auto`, `true`, `false` |
| `TRUST_PROXY_HEADERS` | Trust reverse-proxy client IP headers |
| `RATE_LIMIT_ENABLED` | Enable submission limiting |
| `RATE_LIMIT_REQUESTS` | Requests per window (default 30) |
| `RATE_LIMIT_WINDOW_SECONDS` | Window size (default 60) |

### Providers and tools

`GEMINI_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY`,
`OPENROUTER_BASE_URL`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY`, `XAI_API_KEY`,
`GROK_API_KEY`, `HTTP_LLM_ENDPOINT`, `SERPER_API_KEY`.

### Retention

`RETENTION_TRACE_DAYS` (30), `RETENTION_BATCH_DAYS` (90),
`RETENTION_PROMPT_DAYS` (90). These are consumed by the demo's
`tools/retention.py`, which is run explicitly and never at startup.

> No secrets are documented here. Production templates contain `CHANGE_ME`
> placeholders; the defaults in code are development placeholders.

## 3. Data stores

### Relational database

SQLAlchemy models in `core/database.py`:

```mermaid
erDiagram
    Job ||--o{ Trace : "job_id"
    PromptExecution ||--o| Report : "prompt_id"
    Job ||--o{ BlackboardEntry : "job_id"
    Batch ||--o{ Job : "job_ids (JSON)"
    Graph ||--o{ GraphRun : "graph_id"
    AgentRegistry }o--|| Trace : "agent_name"
```

| Table | Key fields |
|-------|-----------|
| `jobs` | `job_id`, `pipeline_name`, `status`, `inputs`, `outputs`, timestamps |
| `prompt_executions` | `prompt_id`, `prompt_name`, `status`, `inputs`, `outputs` |
| `batches` | `batch_id`, `agent_name`, `status`, `task_count`, `job_ids`, `task_ids`, `inputs`, `outputs` |
| `traces` | `id`, `job_id`, `agent_name`, `event_type`, `parent_id`, `payload`, `timestamp` |
| `memory` | `agent_name`, `job_id`, `key`, `value` |
| `graphs` | `graph_id`, `name`, `owner`, `version`, `nodes`, `edges` |
| `graph_runs` | `run_id`, `graph_id`, `status`, `inputs`, `outputs`, `node_results`, approval fields |
| `blackboard` | `job_id`, `key`, `value`, `updated_by` |
| `agent_registry` | `agent_name`, `meta`, `last_seen` |
| `reports` | `report_id`, `prompt_id`, `question`, `title`, `summary`, `sources`, `findings`, `markdown`, `share_token`, `share_expires_at` |

SQLite is the default (`sqlite:///./laddr.db`); PostgreSQL is used in
production (`DATABASE_URL=postgresql://...`).

### Object storage

S3-compatible storage holds:

- Offloaded large bus responses.
- Report artifacts (`markdown_key`, `html_key`).
- Arbitrary artifacts via `ArtifactStorageTool`.

`InMemoryStorage` is used when no S3 backend is configured.

### Cache

`InMemoryCache` or `RedisCache` stores tool-call results with TTLs.

## 4. Project manifest (`laddr.yml`)

The generated demo project ships:

```yaml
project:
  name: my_agent_system
  broker: redis
  database: sqlite
  storage: minio
  tracing: true
  metrics: true
  agents:
    - coordinator
    - researcher
    - analyst
    - summarizer
```

The CLI writes/updates this file when adding agents and tools.

## 5. Environment files in the demo

| File | Purpose |
|------|---------|
| `my_agent_system/.env` | Local/dev values (must not be committed with secrets) |
| `my_agent_system/.env.prodtest` | Production-like test values |
| `my_agent_system/.env.production.example` | Documented production template with `CHANGE_ME` placeholders |

The production template documents `LADDR_DOMAIN`, database, Redis, MinIO,
API/rate limits, provider keys, per-agent LLM settings, worker scale and
retention. Real deployments must generate fresh secrets (e.g. `openssl rand -hex 32`).

## 6. Configuration precedence

For LLM selection: explicit argument → agent config → per-agent env → global
env. For other backends, explicit `BackendFactory` inputs and environment
variables determine behaviour; there is no per-agent override for queue or
database.

## 7. Practical defaults

- **Local quick start:** `QUEUE_BACKEND=memory`, `DB_BACKEND=sqlite`,
  `LLM_BACKEND=noop`.
- **Production:** Redis Streams, PostgreSQL, MinIO/S3, a real provider key,
  `LADDR_API_KEY` and session secret set.

See [12 — Setup & Installation](12_SETUP_AND_INSTALLATION.md) and
[13 — Deployment Guide](13_DEPLOYMENT_GUIDE.md).
