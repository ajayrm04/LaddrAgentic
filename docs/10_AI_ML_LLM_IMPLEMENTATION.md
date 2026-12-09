# 10 — AI / LLM Implementation

Laddr is an LLM-orchestration framework, not a model-training system. This
document describes how models are selected, prompted, invoked, traced and
augmented with tools.

## 1. Provider abstraction

**Source:** `core/llm.py`, `core/config.py` (`BackendFactory.create_llm_backend`),
`laddr/llms.py`.

`LLMBase` defines the interface:

```python
async def generate(prompt, system=None, **kwargs) -> str
async def generate_stream(prompt, system=None, **kwargs) -> AsyncIterator[str]
```

Implemented backends:

| Class | Provider | Notes |
|-------|----------|-------|
| `NoOpLLM` | none | Echoes the prompt; enables zero-key local runs |
| `OpenAILLM` | OpenAI / compatible | Supports `base_url`, streaming, usage, batch |
| `AnthropicLLM` | Anthropic | Streaming and usage |
| `GeminiLLM` | Google Gemini | Streaming, usage, batch |
| `GroqLLM` | Groq | Streaming, usage, batch |
| `GrokLLM` | xAI Grok | Usage and batch |
| `HTTPLLM` | generic HTTP endpoint | Simple JSON contract |
| `OllamaLLM` | local Ollama | Multi-endpoint probing |

```mermaid
flowchart TD
    A[Agent init] --> B{llm argument?}
    B -- yes --> C[Use provided LLM]
    B -- no --> D{AgentConfig override?}
    D -- yes --> E[Use agent config]
    D -- no --> F{LLM_BACKEND_AGENT env?}
    F -- yes --> G[Use env override]
    F -- no --> H[Global LLM_BACKEND]
    C --> I[BackendFactory.create_llm_backend]
    E --> I
    G --> I
    H --> I
```

The precedence order is: explicit `llm=`, `AgentConfig.llm_backend`,
per-agent environment (`LLM_BACKEND_<AGENT>` / `LLM_MODEL_<AGENT>`, plus legacy
`<agent>_backend` / `<agent>_model`), then the global config.

### Per-run overrides

The dashboard can choose a provider/model for a single prompt. The API
validates the choice with `core/llm_catalog.validate_selection`, then passes
private `_llm_backend` / `_llm_model` keys in the task payload. `Agent.handle`
applies them for the duration of the run and restores the original LLM
afterwards.

## 2. Provider catalogue

**Source:** `core/llm_catalog.py`.

`PROVIDERS` currently lists:

| ID | Label | Default model | Example models |
|----|-------|---------------|----------------|
| `gemini` | Google Gemini | `gemini-2.5-flash` | `gemini-2.5-pro`, `gemini-2.0-flash` |
| `groq` | Groq | `qwen/qwen3.8-27b` | `openai/gpt-oss-120b`, `llama-3.3-70b-versatile` |
| `openai` | OpenAI | `gpt-4o-mini` | `gpt-4o`, `gpt-4.1-mini` |
| `openrouter` | OpenRouter | `openai/gpt-4o-mini` | `google/gemini-2.5-flash`, `qwen/qwen3.8-27b` |

`VALID_BACKENDS` also accepts `noop`, `anthropic`, `grok`, `ollama` and `http`
for per-run selection. The catalogue reports `configured` based on server
credentials — credentials are **never** returned to the dashboard.

When `OPENAI_BASE_URL` points at OpenRouter, the OpenAI entry is relabelled and
exposes OpenRouter-form model IDs; submitting a native OpenAI model ID is
rejected.

## 3. Prompt architecture

Prompts are assembled programmatically in `core/agent_runtime.py`.

### System prompt

`_build_autonomous_system_prompt` composes:

1. Identity: `role`, `goal`, `backstory`, extra instructions.
2. Tool documentation: name, description and JSON schema for every registered
   tool (`_build_tool_documentation`).
3. Delegation policy: available agents and when to delegate.
4. Output contract: a JSON object with an action type and fields.
5. Operating rules: prefer tools over guessing, avoid duplicate calls, finish
   with a complete answer.

### User prompt

`_build_autonomous_user_prompt` composes:

1. The task description, including structured `data` when present.
2. A compact history of prior actions and results.
3. The current iteration index.
4. The shared blackboard snapshot (pinned task/goal plus recent entries).

### Synthesis prompt

When the tool-call or iteration budget is exhausted, `_format_history_for_synthesis`
produces a final synthesis request so the agent can still return a best-effort
answer from the evidence gathered.

## 4. Action protocol

The model is asked to emit a single JSON object:

```json
{"type": "tool", "tool": "web_search", "params": {"query": "..."}}
{"type": "delegate", "agent": "researcher", "task": "..."}
{"type": "finish", "answer": "..."}
```

Robust parsing (`_parse_autonomous_action`, `_parse_autonomous_action_text`)
tolerates code fences and surrounding prose. Malformed output is fed back into
history as an error so the model can correct itself.

## 5. Tool use

- Tools are registered by `@tool` or the `ToolRegistry`; schemas are generated
  from type hints (`create_tool_schema`).
- `Agent.call_tool` validates arguments, checks the cache, invokes the tool and
  records traces.
- System tools are injected automatically: delegation, parallel delegation,
  artifact storage and blackboard.
- MCP tools are registered when providers are connected and re-checked before
  each ReAct iteration.

## 6. MCP (Model Context Protocol)

**Source:** `core/mcp_client.py`, `core/mcp_tools.py`.

- Transports: stdio (spawns a process), HTTP, and SSE.
- `MCPClient` performs the initialize handshake, lists tools and calls them.
- `MCPToolProvider.connect()` starts the transport; `discover_tools()` fetches
  definitions; `register_tools(registry)` wraps each remote tool as a local
  callable with a prefixed name.
- `MultiMCPToolProvider` aggregates multiple providers and is itself a context
  manager.

MCP is optional and guarded by import checks, so the framework works without
MCP dependencies installed.

## 7. Memory and shared state

- `AgentMemory` is an in-process key/value store.
- The database also exposes persistent memory (`memory_put/get/list`) keyed by
  agent and optional `job_id`.
- The **blackboard** provides job-scoped shared state across agents, injected
  into every decision prompt and updated by runtime actions and tool results.

## 8. Tracing and token accounting

- `Agent._trace` writes hierarchical spans: `task_start`, `task_complete`,
  `tool_call`, `tool_result`, `llm_usage`, `delegation`, `task_cancelled`, etc.
- When Langfuse is configured, spans are emitted to Langfuse instead of the
  local trace table (with child spans).
- `DatabaseService.get_metrics` and `get_token_usage` aggregate usage for the
  dashboard.

## 9. Live streaming

When streaming is enabled (`stream` input / config):

- `_llm_generate` consumes `generate_stream`, emits throttled `llm_chunk`
  events (default ~0.25s), and reassembles the final text.
- The dashboard subscribes to `/ws/prompts/{prompt_id}` for live spans.

## 10. Reliability

- `call_with_retry` retries transient provider errors with exponential backoff.
- Rate limits (HTTP 429) are distinguished from quota exhaustion.
- Providers are called lazily; a missing SDK produces a clear error only when
  that provider is actually used.
- Report generation attempts an LLM pass first and falls back to a deterministic
  compiler, so a model outage degrades output quality rather than breaking the
  run.

## 11. What is not implemented

- No model fine-tuning or training pipeline.
- No built-in embedding/vector retrieval pipeline in the framework (pgvector is
  part of the demo Compose stack, not the runtime algorithm).
- No automatic prompt-optimisation loop.
- No guarantee that a provider honours every generation parameter; unsupported
  parameters are ignored or passed through by each backend.

## Related documents

- [05 — Backend Architecture](05_BACKEND_ARCHITECTURE.md)
- [08 — Core Algorithms](08_CORE_ALGORITHMS.md)
- [11 — Dataset & Configuration](11_DATASET_AND_CONFIGURATION.md)
