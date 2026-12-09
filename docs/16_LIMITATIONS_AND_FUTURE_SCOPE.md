# 16 — Limitations & Future Scope

This document records constraints that are visible in the implementation and
reasonable directions for future work. It separates **verified limitations**
(from the code) from **suggested improvements**.

## 1. Architectural limitations

### Single-API assumption for live streams

WebSocket trace/log streaming reads from the database and in-process state. If
the API is scaled to multiple replicas without a shared pub/sub layer, a client
may connect to an instance that does not observe another instance's writes.
Redis is used for the bus, but the trace WebSocket handlers poll the database
rather than subscribing to a shared trace channel.

### Inline workers and in-process state

`AgentRunner` can start inline workers for convenience. This couples a run to
the API process. In a distributed deployment you should rely on dedicated
worker containers and disable inline workers if you want strict separation.

### Coordinator complexity in prompts

The ReAct prompt includes tool schemas, agents and history. With many tools or a
large blackboard, prompts can grow substantially. The code truncates history and
blackboard entries, but there is no token-budget-aware prompt planner.

### Best-effort side effects

Reports, storage, MCP registration and tracing are deliberately non-fatal. This
improves resilience but means a failure can silently degrade output (e.g. a
report falls back to the deterministic compiler, or traces are missing) without
failing the run.

## 2. Functional limitations

| Area | Limitation |
|------|-----------|
| Kafka | `KafkaBus` is experimental and not used by the provided deployment |
| Graph approval | Human-in-the-loop approval is limited to graph runs (`awaiting_approval`) |
| Graph tool nodes | Tool nodes execute through an owning agent, not a standalone tool sandbox |
| Agent `max_retries`/`timeout` | Accepted but not enforced by the runtime |
| Provider parameters | Not every provider honours every generation parameter |
| Report verification | Quote/claim verification is heuristic; it does not prove factual correctness |
| Frontend tests | No automated browser/E2E tests are committed |
| Migrations | Tables are auto-created; there is no full migration toolchain in the runtime |
| Retention | `tools/retention.py` must be run manually; it is not scheduled |
| Batch waiting | `wait=true` blocks up to 300 seconds per task |
| Pagination | Most list endpoints support only a `limit` (some also `offset`) |

## 3. Security limitations

- If `LADDR_API_KEY` is unset, API-key authentication is disabled. This is
  convenient locally but unsafe on an untrusted network.
- The dashboard's API-key injection relies on the dashboard proxy being the only
  path to the API. Exposing the API directly bypasses the session model.
- Docker socket access (for log streaming) grants significant host privileges to
  the API container.
- Rate limiting is per-process unless Redis is configured, so multiple API
  replicas without Redis would each enforce separate limits.
- Session tokens are stateless; there is no server-side revocation list other
  than rotating `LADDR_SESSION_SECRET` (which logs everyone out).

## 4. Operational limitations

- The production Compose stack targets a single VM, not a cluster.
- No built-in autoscaling; worker replicas are set manually.
- No bundled metrics exporter for Prometheus/Grafana; metrics are exposed via
  the API and stored traces.
- Backup/restore scripts assume the Compose service names and volume layout.
- The dashboard and API share an origin assumption; cross-origin deployments
  require CORS and cookie configuration.

## 5. Data limitations

- SQLite is the default and is fine for local use but not for concurrent
  multi-writer production workloads.
- Large responses require object storage; without it, very large payloads may
  exceed bus limits.
- The blackboard is job-scoped and not garbage-collected automatically; retention
  tooling handles cleanup.
- Reports store structured JSON and rendered artifacts; there is no full-text
  search across report bodies in the API surface.

## 6. Suggested future scope

The following are *suggestions*, not implemented features:

1. **Shared trace fan-out** — publish trace events to Redis pub/sub so any API
   replica can serve live streams.
2. **Token-budget prompt planner** — measure and trim prompts against a model's
   context window before generation.
3. **First-class migrations** — integrate Alembic for schema evolution.
4. **Scheduled retention** — run retention as a cron/systemd timer with
   observability.
5. **Frontend test suite** — add component and Playwright E2E tests.
6. **Kafka hardening** — add integration tests and operational docs before
   promoting it beyond experimental.
7. **Agent-level resource limits** — enforce `max_retries`/`timeout` and add
   per-agent concurrency caps.
8. **Structured evaluation** — a built-in harness for scoring agent outputs
   (the current `check` command targets a DiagnosticAgent, not evaluation).
9. **Richer graph semantics** — standalone tool nodes, loops with guards, and
   durable checkpoints.
10. **Observability exporters** — OpenTelemetry/Prometheus integration alongside
    Langfuse.
11. **Multi-tenant isolation** — per-tenant API keys, quotas and data
    partitioning.
12. **Report fact-checking** — stronger source verification and contradiction
    detection.

## 7. Known sharp edges

- Provider model names change frequently; the catalogue in
  `core/llm_catalog.py` is a curated snapshot and may lag vendor releases.
- The `noop` LLM makes tests and local runs easy but can mask prompt issues.
- Web search depends on `SERPER_API_KEY`; without it, tools return structured
  error objects rather than raising, so agents must handle them.
- The default storage credentials in `config.py` are placeholders and must be
  replaced in any shared environment.

## 8. How to interpret limitations

Most limitations are deliberate trade-offs that keep the framework small and
local-first. The core execution path is functional; the edges listed here are
where operators should add infrastructure, tests or process before scaling.

See [15 — Features & Capabilities](15_FEATURES_AND_CAPABILITIES.md) for the
maturity classification and [17 — Conclusion](17_CONCLUSION_AND_PROJECT_SUMMARY.md)
for the summary.
