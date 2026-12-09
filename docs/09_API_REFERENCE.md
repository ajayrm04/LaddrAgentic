# 09 — API Reference

The API is implemented in `lib/laddr/src/laddr/api/main.py` using FastAPI. All
endpoints below exist in the source. Unless noted, endpoints return JSON.

> Authentication: if `LADDR_API_KEY` is set, protected endpoints require
> `X-API-Key: <key>` or `Authorization: Bearer <key>`. If it is unset, API-key
> authentication is disabled. `/` and `/api/health` are unauthenticated.

> Rate limiting: `POST /api/jobs`, `/api/prompts`, `/api/agents/{agent}/batch`
> and `/api/batches/{id}/add-tasks` use per-client rate limiting when enabled.

## 1. Meta

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Service info: name, version, status, dashboard/docs URLs |
| GET | `/api/health` | Real dependency checks (DB, bus, storage, tracing). Returns `200` healthy, `503` degraded. Unauthenticated. |

### `GET /api/health` response shape

```json
{
  "status": "ok",
  "version": "0.9.6",
  "components": {
    "database": "SQLite",
    "storage": "MinIO",
    "message_bus": "REDIS",
    "tracing": {"enabled": true, "backend": "database"}
  },
  "checks": {
    "database": {"ok": true},
    "message_bus": {"ok": true},
    "storage": {"ok": true}
  }
}
```

## 2. Authentication

Dashboard session endpoints (cookie-based):

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/auth/login` | Validate username/password against `LADDR_DASH_USERS`; sets signed HttpOnly cookie |
| POST | `/api/auth/logout` | Clears the session cookie |
| GET | `/api/auth/session` | Returns current session (`authenticated`, `username`) |
| GET | `/api/auth/verify` | Used by nginx `auth_request`; verifies the cookie |

Requests model: `LoginRequest {username, password}`. Login returns `401` on bad
credentials, `429` when rate-limited, `503` when dashboard login is not
configured.

## 3. Jobs

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/jobs` | Submit a job/pipeline run |
| GET | `/api/jobs` | List jobs (`limit`, `offset`) |
| GET | `/api/jobs/{job_id}` | Get a job's status and result |
| POST | `/api/jobs/{job_id}/replay` | Replay a job (`ReplayJobRequest`) |

Request model: `SubmitJobRequest {pipeline_name, inputs}`.

## 4. LLM providers

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/llm/providers` | Curated provider/model catalogue and which providers are configured |

Response includes `id`, `label`, `configured`, `default_model`, `models`,
`notes`, `env_keys`, and the server default backend/model.

## 5. Prompts

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/prompts` | Submit a prompt execution (non-blocking) |
| GET | `/api/prompts` | List prompt executions (`limit`) |
| GET | `/api/prompts/{prompt_id}` | Get status/result |
| POST | `/api/prompts/{prompt_id}/cancel` | Request cooperative cancellation |

Request model:

```json
{
  "prompt_name": "coordinator",
  "inputs": {"query": "..."},
  "mode": "single | sequential | blackboard",
  "agents": ["researcher", "analyst"],
  "stream": true,
  "llm_backend": "gemini",
  "llm_model": "gemini-2.5-flash"
}
```

Submit response: `{prompt_id, status: "running", agent, mode, agents}`.

## 6. Reports

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/reports` | List reports (`limit`, filters) |
| POST | `/api/reports/backfill` | Backfill reports for completed prompts |
| GET | `/api/reports/shared/{token}` | Public report metadata by share token |
| GET | `/api/reports/shared/{token}/html` | Public HTML report |
| GET | `/api/reports/{report_id}` | Report metadata |
| GET | `/api/reports/{report_id}/markdown` | Download markdown |
| GET | `/api/reports/{report_id}/html` | Download HTML |
| POST | `/api/reports/{report_id}/share` | Create/refresh a share link (`ShareReportRequest`) |
| DELETE | `/api/reports/{report_id}` | Delete a report |

## 7. Graphs

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/graphs` | List graphs (`limit`, `owner`) |
| POST | `/api/graphs` | Create graph (`CreateGraphRequest`) |
| GET | `/api/graphs/{graph_id}` | Get graph |
| PUT | `/api/graphs/{graph_id}` | Update graph (`UpdateGraphRequest`) |
| DELETE | `/api/graphs/{graph_id}` | Delete graph |
| POST | `/api/graphs/{graph_id}/run` | Run graph (`RunGraphRequest`) |
| GET | `/api/graphs/{graph_id}/runs` | List runs |
| GET | `/api/graphs/{graph_id}/runs/{run_id}` | Get run |
| POST | `/api/graphs/{graph_id}/runs/{run_id}/approve` | Approve an awaiting run |
| GET | `/api/graphs/{graph_id}/export` | Export graph JSON |
| POST | `/api/graphs/import` | Import graph JSON |

Graph models: `GraphNodeModel`, `GraphEdgeModel`. Node types: `input`, `agent`,
`tool`, `conditional`, `merge`, `output`.

## 8. Blackboard

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/blackboard/{job_id}` | Get all entries |
| GET | `/api/blackboard/{job_id}/{key}` | Get one entry |
| PUT | `/api/blackboard/{job_id}/{key}` | Set an entry (JSON body) |
| DELETE | `/api/blackboard/{job_id}/{key}` | Delete one entry |
| DELETE | `/api/blackboard/{job_id}` | Clear all entries for a job |

## 9. Agents and batches

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/agents` | List registered agents |
| GET | `/api/agents/{agent_name}/chat` | Chat with an agent (`AgentChatRequest`) |
| GET | `/api/agents/{agent_name}/tools` | Tool metadata for an agent |
| POST | `/api/agents/{agent_name}/batch` | Submit multiple tasks (`BatchTasksRequest`) |
| GET | `/api/batches` | List batches |
| GET | `/api/batches/{batch_id}` | Get batch metadata |
| POST | `/api/batches/{batch_id}/add-tasks` | Add tasks to an existing batch (`AddTasksToBatchRequest`) |
| GET | `/api/responses/{task_id}/resolved` | Resolve a potentially offloaded response |

Batch submission returns `{batch_id, agent_name, status, task_count, task_ids,
job_ids, trace_ids}` and, when `wait=true`, `results`.

## 10. Traces and metrics

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/traces` | List traces (`agent`, `limit`) |
| GET | `/api/traces/grouped` | Grouped trace view (`limit`) |
| GET | `/api/traces/{trace_id}` | Get a trace |
| GET | `/api/metrics` | Aggregate metrics and token usage |

## 11. Logs

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/logs/containers` | List Docker containers |
| GET | `/api/logs/containers/{container_name}` | Fetch container logs (`tail`, etc.) |

Container log access relies on the Docker socket being mounted into the API
container (`/var/run/docker.sock` in the demo Compose file).

## 12. WebSockets

| Path | Description |
|------|-------------|
| `/ws/logs/{container_name}` | Tail container logs |
| `/ws/events` | Generic event stream |
| `/ws/prompts/{prompt_id}` | Live hierarchical trace spans for a prompt |
| `/ws/batches/{batch_id}` | Live trace updates for a batch |

WebSocket authentication mirrors REST: the session cookie or API key is
verified before the connection is accepted.

## 13. Request models (summary)

| Model | Fields |
|-------|--------|
| `SubmitJobRequest` | `pipeline_name`, `inputs` |
| `SubmitPromptRequest` | `prompt_name`, `inputs`, `mode`, `agents`, `stream`, `llm_backend`, `llm_model` |
| `ReplayJobRequest` | `reexecute` (bool) |
| `AgentChatRequest` | `message`, `wait`, `timeout`, `llm_backend`, `llm_model` |
| `BatchTasksRequest` | `tasks`, `wait`, `batch_id`, `llm_backend`, `llm_model` |
| `AddTasksToBatchRequest` | `agent_name`, `tasks`, `wait`, `llm_backend`, `llm_model` |
| `LoginRequest` | `username`, `password` |
| `ShareReportRequest` | `expires_in_days` (default 30) |
| `BackfillReportsRequest` | `prompt_ids`, `limit`, `force` |
| `CreateGraphRequest` / `UpdateGraphRequest` | `name`, `description`, `owner`, `nodes`, `edges` |
| `RunGraphRequest` | `inputs` |
| `GraphNodeModel` | `id`, `type`, `agent_name`, `tool_name`, `config`, `position` |
| `GraphEdgeModel` | `id`, `source`, `target`, `condition`, `label` |

## 14. Error conventions

- `401` — missing/invalid API key or session.
- `404` — resource not found (job, prompt, report, graph, batch).
- `429` — rate limit exceeded.
- `500` — unexpected server error; `detail` contains a message.
- `503` — health check degraded or login not configured.

FastAPI's interactive docs are served at `/docs` (and proxied by the dashboard
at `/api/docs`).

## Related documents

- [05 — Backend Architecture](05_BACKEND_ARCHITECTURE.md)
- [07 — Data Flow & Execution](07_DATA_FLOW_AND_EXECUTION.md)
