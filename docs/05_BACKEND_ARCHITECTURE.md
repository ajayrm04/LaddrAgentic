# 05 — Backend Architecture

This document describes the Python backend that lives under
`lib/laddr/src/laddr`. It covers the runtime, configuration, message bus,
database, tooling, storage and supporting services.

## 1. Public API surface

`lib/laddr/src/laddr/__init__.py` exports:

```python
Agent, AgentRunner, WorkerRunner, tool, run_agent,
LaddrConfig, AgentConfig, BackendFactory,
DatabaseService, RedisBus, MemoryBus, ToolRegistry, discover_tools,
MCPToolProvider, MultiMCPToolProvider,
override_system_tool, list_tool_overrides, clear_tool_overrides, get_tool_override,
TaskDelegationTool, ParallelDelegationTool, ArtifactStorageTool,
```

`Agent(...)` is a factory that builds a `CoreAgent` from an `AgentConfig` and
`LaddrConfig`. Note that `max_retries` and `timeout` are accepted for
forward-compatibility but not used by the runtime.

## 2. Configuration (`core/config.py`)

`LaddrConfig` is a `pydantic-settings` `BaseSettings` model. Key fields and
defaults:

| Field | Env var | Default |
|-------|---------|---------|
| `queue_backend` | `QUEUE_BACKEND` | `redis` |
| `db_backend` | `DB_BACKEND` | `sqlite` |
| `llm_backend` | `LLM_BACKEND` | `noop` |
| `llm_model` | `LLM_MODEL` | `None` |
| `openai_base_url` | `OPENAI_BASE_URL` | `None` |
| `cache_backend` | `CACHE_BACKEND` | `inmemory` |
| `database_url` | `DATABASE_URL` | `sqlite:///./laddr.db` |
| `redis_url` | `REDIS_URL` | `redis://localhost:6379` |
| `kafka_bootstrap` | `KAFKA_BOOTSTRAP` | `None` |
| `storage_endpoint` | `STORAGE_ENDPOINT` | MinIO-style default |
| `storage_access_key` | `STORAGE_ACCESS_KEY` | placeholder default |
| `storage_secret_key` | `STORAGE_SECRET_KEY` | placeholder default |
| `storage_secure` | `STORAGE_SECURE` | `false` |
| `storage_region` | `STORAGE_REGION` | `None` |
| `storage_bucket` | `STORAGE_BUCKET` | `laddr` |
| `enable_tracing` | `ENABLE_TRACING` | `true` |
| `enable_metrics` | `ENABLE_METRICS` | `true` |
| `langfuse_enabled` | `LANGFUSE_ENABLED` | `true` |
| `enable_large_response_storage` | `ENABLE_LARGE_RESPONSE_STORAGE` | `true` |
| `storage_threshold_kb` | `STORAGE_THRESHOLD_KB` | `100` |
| `enable_inline_workers` | `ENABLE_INLINE_WORKERS` | `true` |
| `api_host` / `api_port` | `API_HOST` / `API_PORT` | `0.0.0.0` / `8000` |
| `api_cors_origins` | `API_CORS_ORIGINS` | localhost dashboard |
| `agent_name` | `AGENT_NAME` | `None` |
| `worker_concurrency` | `WORKER_CONCURRENCY` | `1` |
| `has_coordinator` | `HAS_COORDINATOR` | `false` |
| `coordinator_agent` | `COORDINATOR_AGENT` | `coordinator` |
| `blocking_delegation` | `BLOCKING_DELEGATION` | `true` |
| `rate_limit_enabled` | `RATE_LIMIT_ENABLED` | `true` |
| `rate_limit_requests` | `RATE_LIMIT_REQUESTS` | `30` |
| `rate_limit_window_seconds` | `RATE_LIMIT_WINDOW_SECONDS` | `60` |
| `retention_trace_days` | `RETENTION_TRACE_DAYS` | `30` |
| `retention_batch_days` | `RETENTION_BATCH_DAYS` | `90` |
| `retention_prompt_days` | `RETENTION_PROMPT_DAYS` | `90` |

Provider keys: `GEMINI_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY`,
`ANTHROPIC_API_KEY`, `GROQ_API_KEY`, `XAI_API_KEY`, `GROK_API_KEY`,
`SERPER_API_KEY`. Security: `LADDR_DASH_USERS`, `LADDR_API_KEY`,
`LADDR_SESSION_SECRET`, `LADDR_SESSION_TTL_HOURS`, `LADDR_COOKIE_SECURE`,
`TRUST_PROXY_HEADERS`.

> The default storage credentials in `config.py` are development placeholders,
> not secrets. Production deployments must override them.

### Backend protocols

`config.py` defines `QueueBackend`, `DatabaseBackend`, `LLMBackend` and
`CacheBackend` protocols. `BackendFactory` implements:

- `create_queue_backend()` — `redis` → `RedisBus`, `memory` → `MemoryBus`,
  `kafka` → `KafkaBus`.
- `create_database_backend()` — `DatabaseService`.
- `create_llm_backend(override, model_override, agent_name)` — provider
  selection with per-agent overrides.
- `create_cache_backend()` — `InMemoryCache` or `RedisCache`.
- `create_storage_backend()` — `S3Storage` or `InMemoryStorage`.

## 3. Agent runtime (`core/agent_runtime.py`)

### `AgentMemory`

A tiny in-process key/value store (`put`, `get`, `list`).

### `Agent`

Responsibilities:

- Build backends via `BackendFactory`.
- Resolve the LLM in precedence order:
  1. explicit `llm=` argument,
  2. `AgentConfig.llm_backend`/`llm_model`,
  3. environment `LLM_BACKEND_<AGENT>` / `LLM_MODEL_<AGENT>` (and legacy
     `<agent>_backend` / `<agent>_model`),
  4. global `LaddrConfig.llm_backend`.
- Register user tools and system tools.
- Manage memory, job context, Langfuse span, tracing flags.
- Register heartbeats and connect MCP providers.

Key methods:

| Method | Purpose |
|--------|---------|
| `_llm_generate` | Streaming-aware generation with retry/backoff |
| `_register_system_tools` | Adds delegation/artifact/blackboard tools |
| `connect_bus` | Registers on bus, connects MCP providers, starts heartbeat |
| `handle` | Job entry point; applies per-run LLM overrides, traces, routes coordinator tasks |
| `execute_plan` | Executes an explicit plan (tool/delegate/llm steps) |
| `call_tool` | Validates args, checks cache, invokes tool, traces |
| `delegate` | Sends task to another agent and waits/handles response |
| `autonomous_run` | Starts the ReAct loop |
| `_autonomous_run_loop` | The loop itself |
| `_trace` | Writes DB traces or Langfuse child spans |
| `_build_autonomous_system_prompt` / `_build_autonomous_user_prompt` | Prompt construction |
| `_parse_autonomous_action` / `_parse_autonomous_action_text` | Action parsing |

The ReAct loop is detailed in
[08 — Core Algorithms](08_CORE_ALGORITHMS.md).

## 4. Runtime entry (`core/runtime_entry.py`)

### `AgentRunner.run`

1. Accepts `inputs`, optional `agent_name`, optional `job_id`.
2. Discovers/loads the agent module, recreating the agent instance with
   preserved MCP providers.
3. Creates or reuses a job record.
4. Optionally starts inline workers (`ENABLE_INLINE_WORKERS`).
5. Calls `agent.handle(task)`.
6. Sanitizes and saves the result.
7. Stops inline workers.

It also exposes `_discover_local_agents`, `_start_inline_workers`,
`_stop_inline_workers`, `replay` and `run_pipeline`.

### `WorkerRunner`

A long-running consumer: registers the agent, consumes tasks for
`WORKER_CONCURRENCY` workers, handles each task, publishes responses, and
handles shutdown.

### `run_agent`

Convenience function used by the CLI and tests.

### `_sanitize_for_json`

Recursively converts objects into JSON-safe structures (handling datetimes,
sets, bytes and non-serializable objects) before persistence.

## 5. Message bus (`core/message_bus.py`)

### Messages

- `TaskMessage` — `task_id`, `agent_name`, `payload`, timestamps.
- `ResponseMessage` — `task_id`, `status`, `result`, `error`.

### `RedisBus`

- Task stream: `laddr:tasks:{agent}`.
- Response: stored at `laddr:response:{task_id}` with a 300-second TTL and
  published to a pub/sub channel for waiters.
- Consumer groups: `{agent}_workers`; messages are `XACK`ed and `XDEL`ed after
  processing.
- Large responses are offloaded to storage when enabled.
- Registry keys track agent metadata and last-seen timestamps.
- Cancellation flags stored in Redis.

### `MemoryBus`

In-process `asyncio.Queue`-based implementation with the same interface, used
for tests and single-process local runs.

### `KafkaBus`

Experimental implementation of the same interface on top of Kafka
(`KAFKA_BOOTSTRAP`). Not exercised by the demo deployment.

## 6. Database (`core/database.py`)

Models (tables): `Job`, `PromptExecution`, `Batch`, `Trace`, `Memory`, `Graph`,
`GraphRun`, `BlackboardEntry`, `AgentRegistry`, `Report`.

`DatabaseService` provides:

- Jobs: `create_job`, `save_result`, `get_result`, `list_jobs`.
- Prompts: `create_prompt`, `save_prompt_result`, `update_prompt_status`,
  `get_prompt_result`, `list_prompts`.
- Batches: `create_batch`, `get_batch`, `update_batch_status`,
  `add_tasks_to_batch`, `record_batch_task_result`, `list_batches`.
- Reports: `create_report`, `update_report`, `get_report`,
  `get_report_by_prompt`, `list_reports`, `delete_report`, `set_report_share`,
  `get_report_by_share_token`, `count_reports`.
- Graphs: `create_graph`, `get_graph`, `list_graphs`, `update_graph`,
  `delete_graph`, `create_graph_run`, `get_graph_run`, `list_graph_runs`,
  `update_graph_run`.
- Blackboard: `get_blackboard`, `get_blackboard_value`,
  `set_blackboard_value`, `delete_blackboard_key`, `delete_blackboard`.
- Tracing: `get_job_traces`, `tracing_backend_enabled`, `append_trace`,
  `list_traces`, `get_trace`.
- Memory: `memory_put`, `memory_get`, `memory_list`.
- Registry: `register_agent`, `list_agents`.
- Metrics/usage: `get_metrics`, `get_token_usage`.

`create_tables()` creates the schema on startup.

## 7. Tooling (`core/tooling.py`)

- `@tool(name=..., description=..., trace=..., trace_mask=...)` marks a
  function as a tool and generates a JSON schema from its signature and type
  hints.
- `Tool` wraps callable metadata, validation and invocation.
- `ToolRegistry` stores tools by name and aliases (`register`, `get`, `list`,
  `list_names`, `list_all_names`, `has`).
- `discover_tools(agent_name)` imports `agents.<name>.tools` packages.
- `bind_tools(agent, tools)` binds callables to an agent.
- `register_mcp_tools(registry, provider)` bridges MCP tools into a registry.
- `create_tool_schema(tool)` produces provider-agnostic JSON schemas.

## 8. System tools (`core/system_tools.py`)

- `TaskDelegationTool.delegate_task` — send a task to a worker and wait.
- `ParallelDelegationTool.delegate_parallel` — fan out tasks and gather results.
- `ArtifactStorageTool` — store/retrieve large artifacts.
- `BlackboardTool` — get/set/list/delete job-scoped shared state.
- `split_document` — chunk text with overlap.
- `create_system_tools(message_bus, storage_backend, agent, database)` — returns
  the runtime tools.
- `override_system_tool`, `get_tool_override`, `clear_tool_overrides`,
  `list_tool_overrides` — replace built-in tools.
- `wrap_with_runtime_injection` — injects `_message_bus`, `_artifact_storage`
  and `_agent` into tool functions that request them.
- Blackboard context is propagated through a `ContextVar`, making parallel
  agents safe even when sharing a registry.

## 9. LLM backends (`core/llm.py`, `core/llms_helpers`)

Implemented classes: `NoOpLLM`, `OpenAILLM`, `AnthropicLLM`, `GeminiLLM`,
`GroqLLM`, `GrokLLM`, `HTTPLLM`, `OllamaLLM`. Each supports `generate`,
often `generate_stream`, `generate_with_usage` and `generate_batch`.

`core/llm_errors.py` provides `call_with_retry`, `is_retryable`,
`friendly_llm_error`, `LLMQuotaExceeded` and `LLMTransientError`.

`laddr/llms.py` exposes convenience factories: `openai`, `gemini`, `anthropic`,
`groq`, `grok`, `ollama`, which return wrappers carrying `default_params`.

## 10. Storage and cache

- `storage.py`: `S3Storage` (`ensure_bucket`, `put_object`, `get_object`,
  `list_objects`, `delete_object`, `object_exists`) and `InMemoryStorage`.
- `cache.py`: `InMemoryCache` and `RedisCache` with TTL support.

## 11. Security (`core/auth.py`, `core/ratelimit.py`)

- `auth.py`: parses `LADDR_DASH_USERS`, validates credentials with constant-time
  comparison, issues/validates HMAC-signed session tokens, resolves a session
  secret, and determines cookie security.
- `ratelimit.py`: `RateLimiter` with memory or Redis backends, `hit`, `client_ip`
  and `configure_rate_limiter`.

## 12. Observability (`core/langfuse_tracer.py`, `core/reports.py`, `core/graphs.py`)

- Langfuse client factory, enabled only when configured.
- Report compiler and renderer (see [08](08_CORE_ALGORITHMS.md)).
- Graph validation and `GraphExecutor` (see [08](08_CORE_ALGORITHMS.md)).

## 13. MCP (`core/mcp_client.py`, `core/mcp_tools.py`)

Transports: `StdioMCPTransport`, `HttpMCPTransport`, `SSEMCPTransport`.
`MCPClient` implements initialize, list tools and call tool.
`MCPToolProvider` connects, discovers tools and registers them with a prefix;
`MultiMCPToolProvider` aggregates several providers.

## 14. API layer

`api/main.py` is documented in detail in
[09 — API Reference](09_API_REFERENCE.md).

## Related documents

- [07 — Data Flow & Execution](07_DATA_FLOW_AND_EXECUTION.md)
- [08 — Core Algorithms](08_CORE_ALGORITHMS.md)
- [10 — AI / LLM Implementation](10_AI_ML_LLM_IMPLEMENTATION.md)
