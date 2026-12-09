# 02 — System Architecture

## Architectural style

Laddr is a **layered, service-oriented, distributed agent runtime**. The same
Python package can run as:

- a **library** imported into a script (`run_agent`, `AgentRunner`),
- an **API server** (`python -m laddr.api.main`),
- a **worker** consuming tasks from the message bus (`WorkerRunner`),
- a **CLI** that scaffolds and orchestrates Docker projects.

The architecture separates *control plane* concerns (API + dashboard) from
*data plane* concerns (workers processing tasks), communicating over a message
bus and shared persistence.

## Component architecture

```mermaid
flowchart TB
    subgraph Client["Client tier"]
        Browser[React Dashboard]
        CLI[Laddr CLI]
        Script[User Python script]
    end

    subgraph Control["Control plane"]
        API[FastAPI API server]
        WS[WebSocket event streams]
    end

    subgraph Runtime["Agent runtime"]
        Runner[AgentRunner]
        Agent[Agent + ReAct loop]
        Tools[ToolRegistry + system tools]
        MCP[MCP providers]
    end

    subgraph Data["Data plane / infrastructure"]
        Bus[(Message bus<br/>Redis Streams / Memory / Kafka)]
        DB[(Database<br/>SQLite / PostgreSQL)]
        Store[(Object storage<br/>S3 / MinIO / in-memory)]
        Cache[(Cache<br/>in-memory / Redis)]
    end

    subgraph External["External services"]
        LLM[LLM providers]
        Search[Serper / web tools]
        Langfuse[Langfuse tracing]
    end

    Browser --> API
    Browser --> WS
    CLI --> Runner
    Script --> Runner
    API --> Runner
    API --> Bus
    API --> DB
    WS --> DB
    Runner --> Agent
    Agent --> Tools
    Agent --> MCP
    Agent --> Bus
    Agent --> DB
    Agent --> Store
    Agent --> Cache
    Agent --> LLM
    Tools --> Search
    Agent --> Langfuse
```

## Layered view

| Layer | Modules | Responsibility |
|-------|---------|----------------|
| Presentation | `dashboard/src`, `laddr/api/main.py` | Authoring, observation, API surface |
| Orchestration | `core/runtime_entry.py`, `api/main.py` | Job lifecycle, chains, batches, graphs |
| Agent | `core/agent_runtime.py` | Planning, ReAct loop, tool calls, delegation |
| Tooling | `core/tooling.py`, `core/system_tools.py`, `core/mcp_*` | Tool registration, validation, MCP |
| Integration | `core/message_bus.py`, `core/llm.py`, `core/storage.py`, `core/cache.py` | Pluggable backends |
| Persistence | `core/database.py` | SQLAlchemy models and high-level queries |
| Configuration | `core/config.py`, `core/llm_catalog.py` | Environment-driven settings |
| Cross-cutting | `core/auth.py`, `core/ratelimit.py`, `core/langfuse_tracer.py`, `core/llm_errors.py` | Security, retries, tracing |

## Runtime topology

A typical Docker deployment (`my_agent_system/docker-compose.yml`) runs:

```mermaid
flowchart LR
    subgraph VM["Docker Compose host"]
        PG[(postgres:16)]
        RD[(redis:7)]
        MN[(MinIO / S3-compatible)]
        API[api container]
        DASH[dashboard container]
        C[coordinator_worker]
        R[researcher_worker]
        A[analyst_worker]
        S[summarizer_worker]
    end
    DASH -- /api,/ws --> API
    API --> PG
    API --> RD
    API --> MN
    C --> RD
    R --> RD
    A --> RD
    S --> RD
    C --> PG
    R --> PG
    A --> PG
    S --> PG
```

Workers are replicated with Compose `deploy.replicas` (scaled by
`COORDINATOR_SCALE`, `RESEARCHER_SCALE`, etc.). Each worker registers itself on
the bus and consumes tasks for its agent name.

## Key runtime objects

### `LaddrConfig`

`lib/laddr/src/laddr/core/config.py` — a `pydantic-settings` `BaseSettings`
model that reads environment variables and `.env`. It is the single source of
truth for backend selection and connection settings.

### `BackendFactory`

Creates queue, database, LLM, cache and storage backends from a `LaddrConfig`.
It implements sensible defaults:

- When neither `QUEUE_BACKEND` nor `REDIS_URL` is present in the environment,
  the factory uses an in-memory bus even though the config default is `redis`,
  so local single-process runs need no broker.
- Large responses above `storage_threshold_kb` are offloaded to object storage
  (best-effort; storage setup failure is non-fatal).
- LLM creation honours per-agent overrides.

### `Agent`

`core/agent_runtime.py` — the execution unit. It owns a tool registry, an LLM,
backends, memory, tracing and the autonomous loop. `Agent.handle(task)` is the
entry point invoked by workers; it sets up job context and runs
`autonomous_run`.

### `AgentRunner`

`core/runtime_entry.py` — orchestrates a single run:

1. Resolve the agent module and (re-)instantiate the agent.
2. Create/reuse a job record.
3. Optionally start inline workers.
4. Execute the agent and persist the result.
5. Stop inline workers if they were started.

### `WorkerRunner`

Consumes tasks from the bus in a loop, calls `agent.handle`, publishes the
response, and registers heartbeats.

## Message bus abstraction

`core/message_bus.py` defines a common shape used by all buses:

| Operation | Purpose |
|-----------|---------|
| `register_agent(name, metadata)` | Publish liveness/metadata |
| `publish_task(agent_name, task)` | Enqueue work, returns a `task_id` |
| `consume_tasks(agent_name, block_ms, count)` | Worker pulls work |
| `publish_response(task_id, response)` | Deliver result |
| `wait_for_response(task_id, timeout_sec)` | Blocking result retrieval |
| `list_agents()` / `get_registered_agents()` | Discovery |
| `get_queue_depth(name)` | Backpressure visibility |
| `health_check()` | Readiness |
| `cancel_job(job_id)` / `is_canceled(job_id)` | Cooperative cancellation |

Redis keys are namespaced (`laddr:tasks:{agent}`, `laddr:response:{task_id}`,
and consumer groups `{agent}_workers`). See
[05 — Backend Architecture](05_BACKEND_ARCHITECTURE.md) for exact details.

## Persistence model

`core/database.py` defines these SQLAlchemy tables:

`jobs`, `prompt_executions`, `batches`, `traces`, `memory`, `graphs`,
`graph_runs`, `blackboard`, `agent_registry`, `reports`.

Traces support hierarchical spans via `parent_id`. Reports store structured
findings, sources, markdown/HTML artifacts and share tokens.

## Security architecture

- **API key** (`LADDR_API_KEY`) is optional; when set, all mutating/reading REST
  endpoints require `X-API-Key` or `Authorization: Bearer`.
- **Dashboard sessions** are HMAC-signed, stateless tokens in an HttpOnly
  cookie (`core/auth.py`). The browser never holds the API key.
- **Rate limiting** applies to cost-bearing submission endpoints
  (`jobs`, `prompts`, `batches`) using an in-memory or Redis counter.
- **CORS** is restricted to configured origins; wildcard is deliberately
  excluded when credentials are used.

## Failure and resilience characteristics

- Agent runs retry transient LLM errors with exponential backoff
  (`core/llm_errors.py`, `call_with_retry`).
- Large responses are offloaded to storage so the bus payload stays small.
- Background report compilation failures are logged, never fatal.
- Health checks report degraded status without leaking credentials.
- Cancellation is cooperative and checked between ReAct iterations.

## Related documents

- [05 — Backend Architecture](05_BACKEND_ARCHITECTURE.md)
- [06 — Frontend Architecture](06_FRONTEND_ARCHITECTURE.md)
- [07 — Data Flow & Execution](07_DATA_FLOW_AND_EXECUTION.md)
