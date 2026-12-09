# 00 — Project Overview

## What is Laddr?

**Laddr** is a small-surface, high-abstraction framework for building
**distributed multi-agent systems** powered by large language models (LLMs). It
is distributed as a Python package (`lib/laddr`, importable as `laddr`) and is
versioned `0.9.6` (`lib/laddr/src/laddr/__init__.py`). It combines:

- An **agent runtime** with a ReAct-style autonomous loop.
- A **message bus** for distributing work across worker processes/containers.
- A **database layer** for jobs, prompts, batches, traces, memory, blackboards,
  graphs and cited reports.
- A **FastAPI** HTTP + WebSocket API.
- A **React** observability and authoring dashboard.
- A **CLI** (`laddr`) that scaffolds projects and orchestrates Docker.

The repository also contains a fully generated demo/scaffold project,
`my_agent_system/`, which wires four agents (coordinator, researcher, analyst,
summarizer) into a Docker Compose stack.

## Key facts

| Attribute | Value |
|-----------|-------|
| Project name | Laddr |
| Package version | `0.9.6` |
| License | Apache 2.0 (`LICENSE`) |
| Primary language | Python 3.10+ (backend/library), TypeScript/React (dashboard) |
| Public Python API | `Agent`, `AgentRunner`, `WorkerRunner`, `tool`, `run_agent`, `LaddrConfig`, `AgentConfig`, `BackendFactory`, `DatabaseService`, `RedisBus`, `MemoryBus`, `ToolRegistry`, `discover_tools`, MCP providers, system-tool overrides |
| API framework | FastAPI + Uvicorn |
| Default message bus | Redis Streams (`queue_backend="redis"`); in-memory fallback |
| Default database | SQLite (`sqlite:///./laddr.db`); PostgreSQL supported |
| Default LLM backend | `noop` (echo) unless configured |
| Dashboard | React 18 + Vite + TanStack Query + Tailwind |
| Deployment | Docker Compose (dev and production variants) |

## Two ways to run agents

Laddr detects how to orchestrate agents automatically
(`my_agent_system/main.py`, `README.md`):

```mermaid
flowchart TD
    A[Incoming task / prompt] --> B{coordinator agent exists?}
    B -- yes --> C[Coordinator mode]
    C --> D[Coordinator decomposes task]
    D --> E[delegate_task / delegate_parallel]
    E --> F[Worker agents process subtasks]
    F --> G[Coordinator synthesizes final answer]
    B -- no --> H{more than one agent?}
    H -- yes --> I[Sequential mode]
    I --> J[agent 1 -> agent 2 -> ... -> agent N]
    H -- no --> K[Single-agent mode]
```

1. **Coordinator-Orchestrator mode** — a coordinator agent receives the request
   and uses the built-in `delegate_task` tool to fan out work, then synthesizes
   the results.
2. **Sequential Deterministic mode** — agents run in a fixed chain, each
   receiving the previous agent's output (`_run_sequential_chain` in
   `lib/laddr/src/laddr/api/main.py`).
3. **Blackboard mode (parallel)** — multiple agents run concurrently and share
   a job-scoped key/value blackboard (`_run_blackboard_chain`).
4. **Single-agent mode** — one agent runs in isolation.

## Principal capabilities

- **Autonomous ReAct loop** with tool calling, delegation, cancellation,
  deduplication and iteration/tool-call limits
  (`Agent._autonomous_run_loop`).
- **Distributed execution** through Redis Streams consumer groups, an in-memory
  bus for tests/single-process, and a Kafka backend (experimental).
- **Built-in system tools**: task delegation, parallel delegation, artifact
  storage, blackboard, and a document splitter.
- **Tool framework** with `@tool`, auto-discovery from `agents.<name>.tools`,
  JSON-schema generation from type hints, validation, and per-tool caching.
- **Optional MCP integration** over stdio, HTTP and SSE transports.
- **Observability**: hierarchical database traces, optional Langfuse tracing,
  metrics, token usage, container log streaming over WebSockets.
- **Cited reports**: every completed prompt can be compiled into a structured,
  source-cited report with deterministic fallback when no LLM is available.
- **Visual graphs**: a DAG editor and executor for agent/tool/conditional
  workflows.
- **Batches**: fan-out many tasks to a worker and correlate results.
- **Server-side dashboard authentication** using signed HttpOnly cookies.

## Repository at a glance

| Path | Role |
|------|------|
| `lib/laddr/src/laddr/` | The framework package |
| `lib/laddr/src/laddr/core/` | Runtime, config, buses, DB, tools, LLM, reports, graphs |
| `lib/laddr/src/laddr/api/` | FastAPI application |
| `lib/laddr/src/laddr/cli/` | Click-based CLI |
| `lib/laddr/tests/` | Pytest suite |
| `dashboard/` | React + Vite dashboard |
| `my_agent_system/` | Generated demo project and deployment assets |
| `docs/` | Documentation (upstream guides + this package) |
| `mkdocs.yml` | MkDocs site configuration |

## What Laddr is *not*

- It is **not** a hosted SaaS product; it is a framework and a set of
  containers you run yourself.
- It is **not** tied to a single LLM vendor — OpenAI, Gemini, Anthropic, Groq,
  Grok/xAI, OpenRouter, Ollama and a generic HTTP/OpenAI-compatible endpoint
  are supported.
- It does **not** require Redis or PostgreSQL to start — the in-memory bus and
  SQLite make local development possible with no external services.

See [02 — System Architecture](02_SYSTEM_ARCHITECTURE.md) for how the pieces
fit together, and [15 — Features & Capabilities](15_FEATURES_AND_CAPABILITIES.md)
for an honest implemented/partial/experimental breakdown.
