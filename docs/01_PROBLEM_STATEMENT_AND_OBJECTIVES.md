# 01 — Problem Statement & Objectives

## The problem

Building a multi-agent LLM system that is more than a notebook demo requires
solving a cluster of problems that frameworks often leave to the user:

1. **Orchestration** — deciding when one agent is enough, when work should be
   delegated, and how to combine partial results without losing context.
2. **Distribution** — running agents as independent workers that can scale
   horizontally, survive restarts, and communicate reliably.
3. **Observability** — understanding what an agent did, which tools it called,
   how long things took, and how many tokens were spent.
4. **Data plumbing** — persisting jobs, prompts, batches, traces, memory,
   shared scratch state and generated artifacts.
5. **Tooling** — defining tools safely, validating inputs, caching results and
   integrating external tool servers.
6. **Provider flexibility** — switching LLM vendors per agent or per run
   without rewriting the runtime.
7. **Operability** — one-command local development and a realistic production
   deployment path.
8. **Trustworthy output** — producing answers that can be traced back to
   sources rather than opaque text.

Laddr addresses these as a cohesive runtime rather than a thin wrapper around a
model SDK.

## Objectives

### Primary objectives

| # | Objective | Where it is realised |
|---|-----------|----------------------|
| O1 | Provide a minimal, high-level API (`Agent(...)`, `@tool`, `AgentRunner`) | `laddr/__init__.py`, `core/agent_runtime.py`, `core/tooling.py` |
| O2 | Run agents autonomously with a ReAct decision loop | `Agent.autonomous_run` / `_autonomous_run_loop` |
| O3 | Support coordinator, sequential, blackboard and single-agent orchestration | `api/main.py`, `core/runtime_entry.py` |
| O4 | Distribute work across processes via a pluggable message bus | `core/message_bus.py` |
| O5 | Persist all execution state with a pluggable database | `core/database.py` |
| O6 | Expose a complete HTTP/WebSocket API | `api/main.py` |
| O7 | Ship an authoring + observability dashboard | `dashboard/src` |
| O8 | Make local setup and production deployment reproducible | `cli/`, `my_agent_system/` |

### Secondary objectives

- Pluggable LLM backends with per-agent and per-run overrides.
- Built-in system tools for delegation, artifacts and collaboration.
- Optional MCP tool servers.
- Cited report generation with a deterministic fallback.
- Visual workflow graphs.
- Server-side session authentication and per-client rate limiting.
- Horizontal scaling of workers via Docker Compose.

## Non-goals

The repository does not attempt to provide:

- A managed cloud control plane or multi-tenant SaaS.
- A model training or fine-tuning pipeline.
- A vector database or retrieval-augmented-generation engine (PostgreSQL with
  pgvector is used by the generated Compose stack, but the framework itself
  does not implement a RAG pipeline).
- Guaranteed exactly-once delivery semantics across arbitrary failures.
- A visual debugger that can pause and edit arbitrary in-flight tool calls
  (graph approval is limited to graph runs).

## Success criteria

The project is successful when a developer can:

1. `pip install` (or `uv sync`) the package and create an agent in a few lines.
2. Run that agent locally with **no external services** (memory bus + SQLite +
   `noop` LLM) and see a result.
3. Point the agent at a real provider (e.g. Gemini) and have it call tools.
4. Scale the same agent to multiple worker containers behind Redis.
5. Observe executions in the dashboard with traces, metrics and logs.
6. Generate a cited report from a completed run.
7. Deploy the same system to a single VM with the provided Compose files.

These criteria map to concrete, testable code paths documented in
[07 — Data Flow & Execution](07_DATA_FLOW_AND_EXECUTION.md) and
[15 — Features & Capabilities](15_FEATURES_AND_CAPABILITIES.md).

## Design principles

The source code reflects a small set of repeated principles:

- **Small public surface, deep internals.** Users mostly touch `Agent`,
  `@tool`, `AgentRunner` and configuration; the runtime handles the rest.
- **Backends as protocols.** Queue, database, cache and LLM are selected
  through `BackendFactory` and environment variables.
- **Best-effort side effects.** Report compilation, storage, tracing and MCP
  registration are wrapped so that failure never crashes the agent run.
- **Deterministic fallbacks.** When an LLM is unavailable, reports still render
  and the `noop` backend still returns a result.
- **Internal observability.** Tracing and metrics are stored in the same
  database rather than requiring a separate observability stack, with Langfuse
  as an optional upgrade.
