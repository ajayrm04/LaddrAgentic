# 07 — Data Flow & Execution

This document traces how a request becomes an agent execution and how its
results, traces and side effects are persisted.

## 1. High-level request lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (Dashboard/CLI)
    participant API as FastAPI /api/prompts
    participant DB as DatabaseService
    participant R as AgentRunner
    participant A as Agent
    participant B as MessageBus
    participant W as Worker
    participant L as LLM provider

    C->>API: POST /api/prompts {prompt_name, inputs, mode}
    API->>DB: create_prompt + update status running
    API-->>C: {prompt_id, status: "running"}
    API->>R: run(inputs, agent_name, job_id=prompt_id)
    alt inline worker enabled
        R->>W: start inline worker(s)
    end
    R->>A: agent.handle(task)
    A->>DB: append task_start trace
    loop ReAct iteration
        A->>L: generate(prompt)
        L-->>A: action JSON
        alt action = tool
            A->>A: call_tool (validate, cache)
            A->>DB: trace tool_call/tool_result
        else action = delegate
            A->>B: publish_task(worker, payload)
            B-->>A: response
        else action = finish
            A->>DB: trace task_complete
        end
    end
    A-->>R: {status, result, iterations}
    R->>DB: save result
    R-->>API: result
    API->>DB: compile report (optional) + save_prompt_result
```

## 2. Submission paths

### Prompt submission (`POST /api/prompts`)

Implemented in `api/main.py::submit_prompt`.

1. Validates the optional per-run provider/model with
   `_resolve_llm_selection` → `llm_catalog.validate_selection`.
2. Creates a `PromptExecution` row and marks it `running`.
3. Schedules `_run_in_background` with `asyncio.create_task`.
4. Chooses a mode:
   - `sequential` with >1 agent → `_run_sequential_chain`
   - `blackboard` with >1 agent → `_run_blackboard_chain`
   - otherwise single-agent `runner.run`.
5. Normalises status (`success` → `completed`), sanitizes outputs, compiles a
   cited report when completed, then saves the result.

The response is immediate and non-blocking; the dashboard follows progress via
`/ws/prompts/{prompt_id}` or polling `/api/prompts/{prompt_id}`.

### Job submission (`POST /api/jobs`)

Legacy-compatible job endpoint that runs a pipeline/agent and returns the job
ID. See [09 — API Reference](09_API_REFERENCE.md).

### Batch submission (`POST /api/agents/{agent_name}/batch`)

Publishes every task to the agent's queue with its own `job_id` and
`trace_id`, grouped by `batch_id`. When `wait=true` it blocks up to 300 seconds
per task; otherwise it returns `submitted` immediately. Results are correlated
through `record_batch_task_result` and `get_batch`.

## 3. Agent execution (`AgentRunner.run`)

`core/runtime_entry.py`:

1. **Resolve agent** — imports `agents.<name>` and obtains the module-level
   agent instance; recreates it when needed, preserving MCP providers.
2. **Job context** — creates a job if `job_id` is absent; otherwise reuses the
   supplied `prompt_id` so traces and prompts share an ID.
3. **Inline workers** — when `enable_inline_workers` is true and a queue backend
   is configured, starts local worker tasks so a single-process run still has a
   consumer.
4. **Execute** — calls `agent.handle(task)`.
5. **Persist** — `_sanitize_for_json` then `save_result`.
6. **Cleanup** — stops inline workers.

## 4. `Agent.handle`

The runtime entry point for a task:

1. Sets `current_job_id` and stores it on a `ContextVar` for tools.
2. Applies per-run LLM overrides (`_llm_backend`, `_llm_model`) and remembers
   the base LLM to restore afterwards.
3. Opens a Langfuse span when configured.
4. Emits `task_start`.
5. If the agent is a coordinator, routes the request through the autonomous
   loop with delegation enabled; otherwise it may disable delegation based on
   `_allow_delegation`.
6. Calls `autonomous_run`.
7. Emits `task_complete`/`task_error`, finalizes any batch task result, and
   restores the original LLM.

## 5. The ReAct loop (data perspective)

Each iteration builds two prompts:

- **System prompt** — role, goal, backstory, available tools with schemas,
  available agents, delegation rules, and the expected JSON action format.
- **User prompt** — task description, bounded history of prior actions/results,
  iteration number, and the current shared blackboard.

The LLM returns an action object, parsed by `_parse_autonomous_action` (JSON) or
`_parse_autonomous_action_text` (fallback text parsing). Actions are:

| Action | Effect |
|--------|--------|
| `tool` | Validate + invoke a tool; append result to history |
| `delegate` | Publish a task to another agent; append response |
| `finish` | Persist the final answer and end the run |

Loop guards:

- **Max iterations** — default from `AgentConfig.max_iterations` (factory
  default 5) or `autonomous_run` default 10.
- **Max successful tool calls** — optional `max_tool_calls`.
- **Cancellation** — checked at the start of each iteration via the bus.
- **Duplicate suppression** — exact duplicate tool calls are skipped; for
  `web_search`, queries with >85% Jaccard word overlap are skipped.

See [08 — Core Algorithms](08_CORE_ALGORITHMS.md) for the precise guard logic.

## 6. Delegation flow

```mermaid
sequenceDiagram
    participant Coord as Coordinator
    participant Bus as MessageBus
    participant Worker as Worker Agent

    Coord->>Bus: publish_task(worker, payload)
    Bus-->>Worker: consume_tasks (consumer group)
    Worker->>Worker: handle(payload)
    Worker->>Bus: publish_response(task_id, result)
    Bus-->>Coord: wait_for_response(task_id)
    Coord->>Coord: append result + continue loop
```

- Delegation metadata propagates `job_id`, `_batch_id`, `_batch_index` and the
  active `_llm_backend`/`_llm_model` override.
- `delegate` validates the target agent is active before publishing.
- `ParallelDelegationTool.delegate_parallel` fans out and gathers.

## 7. Blackboard collaboration

In blackboard mode (`_run_blackboard_chain`):

1. Seeding writes `task` and `status_<agent>` entries.
2. Agents run concurrently with `asyncio.gather`.
3. Each agent reads the shared blackboard at every LLM decision point.
4. Agents write `result_<agent>`, `status`, action logs and tool results.
5. The API selects the last agent that produced a non-empty result as the final
   answer, tolerating individual failures.

The blackboard is stored in the `blackboard` table and keyed by `job_id`.

## 8. Persistence timeline

| Step | Table(s) |
|------|----------|
| Prompt submitted | `prompt_executions` |
| Job created | `jobs` |
| Agent starts/completes | `traces` |
| Tool calls | `traces` (`tool_call`, `tool_result`) |
| LLM usage | `traces` (`llm_usage`) |
| Delegation | `traces` + bus messages |
| Blackboard writes | `blackboard` |
| Final result | `prompt_executions.outputs` / `jobs.outputs` |
| Batch results | `batches` |
| Report | `reports` + optional object storage |
| Metrics | `traces`/`jobs` aggregate queries |

## 9. Tracing paths

`Agent._trace(job_id, agent_name, event_type, payload)`:

- If Langfuse is active, emits a child span.
- Otherwise writes a `Trace` row with an optional `parent_id` for hierarchy.

The `/ws/prompts/{prompt_id}` handler reads flat traces and rebuilds a span tree
using `parent_id`, preventing `task_start` events from nesting under other
`task_start` events.

## 10. Error handling

- LLM transient errors are retried with backoff (`call_with_retry`).
- Tool errors are recorded in history and traced; an all-tools-failed run is
  reported as an error.
- Background prompt/report failures are logged and reflected in status.
- Health checks are non-fatal and classify components as `ok` or `degraded`.

## 11. Cancellation

`POST /api/prompts/{prompt_id}/cancel` sets a cancellation flag on the bus.
The agent checks `bus.is_canceled(job_id)` between iterations and returns a
`canceled` status with a partial history.

## Related documents

- [02 — System Architecture](02_SYSTEM_ARCHITECTURE.md)
- [08 — Core Algorithms](08_CORE_ALGORITHMS.md)
- [09 — API Reference](09_API_REFERENCE.md)
