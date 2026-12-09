# 15 — Features & Capabilities

This document classifies capabilities by maturity. Labels:

- **Implemented** — present and wired into the runtime.
- **Partial** — works but with meaningful limits or extra setup.
- **Experimental** — code exists but is not production-hardened.
- **Planned** — scaffolded/mentioned but not functional.

## 1. Core runtime

| Capability | Status | Evidence |
|------------|--------|----------|
| `Agent(...)` factory and public API | Implemented | `laddr/__init__.py` |
| ReAct autonomous loop | Implemented | `Agent.autonomous_run`, `_autonomous_run_loop` |
| Explicit plan execution | Implemented | `Agent.execute_plan`, `_execute_*_step` |
| Tool calling with validation | Implemented | `Agent.call_tool`, `core/tooling.py` |
| Tool result caching | Implemented | `_get_from_cache`, `_put_in_cache`, `core/cache.py` |
| Duplicate-action suppression | Implemented | exact + 85% Jaccard `web_search` dedup |
| Iteration and tool-call limits | Implemented | `max_iterations`, `max_tool_calls` |
| Cancellation | Implemented | `bus.is_canceled`, `/api/prompts/{id}/cancel` |
| Memory (in-process + DB) | Implemented | `AgentMemory`, `DatabaseService.memory_*` |
| Live LLM streaming | Implemented | `_llm_generate`, `llm_chunk` traces |

## 2. Orchestration

| Capability | Status | Evidence |
|------------|--------|----------|
| Coordinator delegation | Implemented | `is_coordinator`, `TaskDelegationTool` |
| Parallel delegation | Implemented | `ParallelDelegationTool.delegate_parallel` |
| Sequential chains | Implemented | `_run_sequential_chain` |
| Blackboard parallel runs | Implemented | `_run_blackboard_chain`, `BlackboardTool` |
| Single-agent mode | Implemented | default `submit_prompt` path |
| Pipelines | Implemented (library/CLI) | `AgentRunner.run_pipeline`, `laddr run pipeline` |
| Batch fan-out | Implemented | `/api/agents/{name}/batch`, batches tables |
| Visual graphs | Implemented | `core/graphs.py`, `/api/graphs/*`, dashboard editor |

## 3. Distribution and infrastructure

| Capability | Status | Evidence |
|------------|--------|----------|
| Redis Streams bus | Implemented | `RedisBus` |
| In-memory bus | Implemented | `MemoryBus` |
| Kafka bus | Experimental | `KafkaBus` |
| Horizontal worker scaling | Implemented | Compose replicas + consumer groups |
| Large-response offload | Implemented | `ENABLE_LARGE_RESPONSE_STORAGE`, storage |
| SQLite persistence | Implemented | `DatabaseService` |
| PostgreSQL persistence | Implemented | SQLAlchemy URL handling |
| S3/MinIO storage | Implemented | `S3Storage` |
| Redis cache | Implemented | `RedisCache` |
| In-memory cache/storage | Implemented | `InMemoryCache`, `InMemoryStorage` |

## 4. LLM providers

| Provider | Status |
|----------|--------|
| OpenAI / OpenAI-compatible | Implemented |
| Gemini | Implemented |
| Anthropic | Implemented |
| Groq | Implemented |
| Grok/xAI | Implemented |
| OpenRouter | Implemented (via OpenAI-compatible client) |
| Ollama | Implemented |
| Generic HTTP endpoint | Implemented |
| NoOp (echo) | Implemented |

Per-run provider/model selection from the dashboard is implemented and
validated server-side.

## 5. Tools and extensibility

| Capability | Status | Evidence |
|------------|--------|----------|
| `@tool` decorator + schema generation | Implemented | `core/tooling.py` |
| Tool auto-discovery | Implemented | `discover_tools` |
| System tool overrides | Implemented | `override_system_tool`, etc. |
| Artifact storage tool | Implemented | `ArtifactStorageTool` |
| Document splitter | Implemented | `split_document` |
| MCP stdio/HTTP/SSE | Implemented (optional dependency) | `core/mcp_client.py`, `core/mcp_tools.py` |
| Multi-MCP aggregation | Implemented | `MultiMCPToolProvider` |

## 6. Observability

| Capability | Status | Evidence |
|------------|--------|----------|
| Hierarchical DB traces | Implemented | `traces` table, `parent_id` |
| Langfuse tracing | Implemented (optional) | `core/langfuse_tracer.py`, `_trace` |
| Metrics endpoint | Implemented | `GET /api/metrics`, `get_metrics` |
| Token usage | Implemented | `llm_usage` traces, `get_token_usage` |
| Live trace WebSockets | Implemented | `/ws/prompts/{id}`, `/ws/batches/{id}` |
| Container log streaming | Implemented | `/ws/logs/{container}`, Docker socket |
| Grouped trace view | Implemented | `GET /api/traces/grouped` |

## 7. Reports

| Capability | Status | Evidence |
|------------|--------|----------|
| Deterministic report generation | Implemented | `deterministic_draft` |
| LLM-assisted report drafting | Implemented | `ReportService._llm_draft` |
| Source extraction from traces | Implemented | `extract_sources` |
| Quote verification / validation | Implemented | `validate_draft` |
| Markdown/HTML rendering | Implemented | `render_markdown`, `render_html` |
| Share links with expiry | Implemented | `set_report_share`, shared endpoints |
| Object-storage artifacts | Implemented | `_store`, `markdown_key`/`html_key` |

## 8. Dashboard

| Capability | Status |
|------------|--------|
| Session login/logout | Implemented |
| Protected routes | Implemented |
| Playground (prompt submission) | Implemented |
| Agent browser + tools view | Implemented |
| Playground history/detail | Implemented |
| Reports list/detail/share | Implemented |
| Trace explorer | Implemented |
| Batches list/detail | Implemented |
| Log streaming | Implemented |
| Settings/health | Implemented |
| Graph editor/runner | Implemented |
| Blackboard panel | Implemented |
| Frontend automated tests | Not present |

## 9. Security and operations

| Capability | Status | Evidence |
|------------|--------|----------|
| Optional API key auth | Implemented | `verify_api_key` |
| Dashboard sessions (HMAC, HttpOnly) | Implemented | `core/auth.py` |
| nginx `auth_request` integration | Implemented | dashboard nginx template |
| Per-client rate limiting | Implemented | `core/ratelimit.py` |
| CORS restriction | Implemented | `CORSMiddleware` config |
| Retention tooling | Implemented (manual) | `my_agent_system/tools/retention.py` |
| Backup/restore scripts | Implemented | `my_agent_system/deploy/` |
| Health checks | Implemented | `/api/health` |
| CLI scaffolding/orchestration | Implemented | `laddr/cli/` |
| Agent manager local service | Implemented | `my_agent_system/agent_manager.py` |

## 10. Explicitly experimental or planned

| Item | Status | Notes |
|------|--------|-------|
| Kafka message bus | Experimental | Implemented interface, not exercised by deployment |
| `max_retries` / `timeout` agent args | Planned | Accepted for compatibility, not used |
| pgvector / RAG pipeline | Not part of framework | pgvector appears in the demo stack only |
| Multi-instance API WebSocket fan-out | Not implemented | Single-API assumption for live streams |
| Frontend E2E tests | Not present | No automated browser tests |
| Automatic schema migrations | Partial | Tables auto-created; `migrations.md` discusses evolution |

## 11. Summary

Laddr's mature core is the **agent runtime + bus + database + API + dashboard**
loop. The most production-ready paths are the Redis/Postgres/MinIO stack and the
coordinator/sequential/blackboard orchestration modes. The most experimental
area is the Kafka bus. Features such as report generation and MCP are robust but
explicitly best-effort/optional by design.
