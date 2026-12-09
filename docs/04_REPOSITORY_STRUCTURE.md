# 04 — Repository Structure

## Top level

```
Laddr/
├── .github/                 # CI workflows / GitHub metadata
├── Assets/                  # Images and static assets
├── dashboard/               # React + Vite dashboard
├── docs/                    # Documentation (upstream + this package)
├── lib/laddr/               # The Python framework package
├── my_agent_system/         # Generated demo project + deployment assets
├── venv/                    # Local virtual environment (not source)
├── laddr.db                 # Default SQLite database created at runtime
├── mkdocs.yml               # MkDocs site configuration
├── pyproject.toml           # uv workspace + lint/type/test config
├── requirements.txt         # Root requirements
├── uv.lock                  # uv lockfile
├── build-docs.sh            # Docs build helper
├── LICENSE                  # Apache 2.0
├── SECURITY.md
└── CODE_OF_CONDUCT.md
```

## `lib/laddr/`

```
lib/laddr/
├── pyproject.toml
├── src/laddr/
│   ├── __init__.py          # Public API + Agent(...) factory
│   ├── llms.py              # User-facing LLM helpers (openai, gemini, ...)
│   ├── api/
│   │   ├── __init__.py
│   │   └── main.py          # FastAPI app, REST + WebSocket endpoints
│   ├── cli/
│   │   ├── main.py          # Click root group
│   │   ├── commands/        # init, add, run, logs, ps, scale, stop, prompt, check, infra
│   │   └── utils/           # docker, config, templates, logger, errors
│   └── core/
│       ├── __init__.py
│       ├── agent_runtime.py # Agent, ReAct loop, prompts, delegation, tracing
│       ├── runtime_entry.py # AgentRunner, WorkerRunner, run_agent
│       ├── config.py        # LaddrConfig, BackendFactory, protocols
│       ├── message_bus.py   # RedisBus, MemoryBus, KafkaBus
│       ├── database.py      # SQLAlchemy models + DatabaseService
│       ├── tooling.py       # @tool, ToolRegistry, discovery, JSON schema
│       ├── system_tools.py  # Delegation, artifacts, blackboard, overrides
│       ├── llm.py           # LLM backend implementations
│       ├── llm_catalog.py   # Provider catalogue + validation
│       ├── llm_errors.py    # Retry/backoff + friendly errors
│       ├── reports.py       # Cited report compiler/renderer/service
│       ├── graphs.py        # DAG validation + GraphExecutor
│       ├── mcp_client.py    # MCP transports + client
│       ├── mcp_tools.py     # MCP tool providers
│       ├── storage.py       # S3Storage, InMemoryStorage
│       ├── cache.py         # InMemoryCache, RedisCache
│       ├── auth.py          # Dashboard sessions
│       ├── ratelimit.py     # Per-client rate limiting
│       └── langfuse_tracer.py
└── tests/
    ├── test_auth.py
    ├── test_batch_endpoints.py
    ├── test_blackboard_context.py
    ├── test_cli_add_agent.py
    ├── test_database_batches.py
    ├── test_database_tracing.py
    ├── test_llm_selection.py
    ├── test_report_endpoints.py
    └── test_reports.py
```

### Core module responsibilities

| Module | Responsibility |
|--------|----------------|
| `agent_runtime.py` | Agent lifecycle, ReAct loop, tool invocation, delegation, tracing, prompt building |
| `runtime_entry.py` | Single-run orchestration, inline workers, job persistence, pipelines |
| `config.py` | Environment configuration and backend factory |
| `message_bus.py` | Distributed task/response transport |
| `database.py` | Models and persistence queries |
| `tooling.py` | Tool abstraction and registry |
| `system_tools.py` | Built-in runtime tools and override registry |
| `llm.py` | Provider-specific LLM clients |
| `reports.py` | Report derivation, rendering, storage |
| `graphs.py` | Graph validation and wave-based execution |
| `mcp_client.py` / `mcp_tools.py` | MCP transport and tool bridging |
| `storage.py` / `cache.py` | Artifact persistence and caching |
| `auth.py` / `ratelimit.py` | Security controls |
| `langfuse_tracer.py` / `llm_errors.py` | Observability and resilience |

## `dashboard/`

```
dashboard/
├── src/
│   ├── main.tsx
│   ├── App.tsx                 # Routes + protected layout
│   ├── index.css
│   ├── components/
│   │   ├── Layout.tsx
│   │   ├── Header.tsx
│   │   ├── Sidebar.tsx
│   │   ├── BlackboardPanel.tsx
│   │   ├── BlackboardRunView.tsx
│   │   ├── ReportView.tsx
│   │   ├── LoadingOverlay.tsx
│   │   └── ui/index.tsx
│   ├── lib/
│   │   ├── api.ts              # Axios instance
│   │   ├── auth.ts             # Session helpers
│   │   ├── config.ts           # API/WS base URLs
│   │   ├── types.ts
│   │   ├── hooks/              # useWebSocket, loading hook
│   │   └── queries/            # TanStack Query hooks per domain
│   └── pages/
│       ├── Dashboard.tsx
│       ├── Login.tsx
│       ├── Agents/{List,Detail}.tsx
│       ├── Playground.tsx
│       ├── PlaygroundHistory.tsx
│       ├── PlaygroundDetail.tsx
│       ├── Reports.tsx
│       ├── ReportDetail.tsx
│       ├── SharedReport.tsx
│       ├── Traces.tsx
│       ├── Batches.tsx
│       ├── BatchDetail.tsx
│       ├── Logs.tsx
│       ├── Settings.tsx
│       ├── Graphs.tsx
│       └── GraphEditor.tsx
├── public/
├── nginx.conf / nginx.conf.template
├── Dockerfile.prod
├── docker-entrypoint.sh
├── vite.config.ts
├── tailwind.config.js
├── postcss.config.js
├── tsconfig.json
├── package.json
└── DESIGN-SYSTEM.md
```

## `my_agent_system/`

```
my_agent_system/
├── agents/
│   ├── coordinator.py          # Orchestrator agent + WorkerRunner entry
│   ├── researcher.py           # Research agent + WorkerRunner entry
│   ├── analyst.py
│   ├── summarizer.py
│   └── __init__.py
├── tools/
│   ├── web_tools.py            # web_search, scrape_url, extract_links
│   ├── communication_tools.py
│   └── retention.py            # Operational retention script
├── deploy/
│   ├── Caddyfile
│   ├── init-vm.sh
│   ├── preflight.sh
│   ├── deploy.sh
│   ├── update.sh
│   ├── backup.sh
│   ├── restore.sh
│   └── healthcheck.sh
├── tests/test_agent_manager.py
├── main.py                     # Local entry point (mode detection)
├── agent_manager.py            # Local agent creation + compose rebuild service
├── laddr.yml                   # Project manifest
├── docker-compose.yml          # Dev stack
├── docker-compose.prod.yml     # Production stack
├── Dockerfile / Dockerfile.prod
├── requirements.txt
├── .env / .env.example / .env.prodtest / .env.production.example
├── DEPLOYMENT.md
└── README.md
```

## `docs/`

The folder contains both the pre-existing upstream guides and this numbered
documentation package:

- Upstream: `agent-config.md`, `api-reference.md`, `cli.md`,
  `getting-started.md`, `local-runtime.md`, `migrations.md`, `tool-config.md`.
- This package: `README.md`, `00_…` through `17_…`, plus the existing files.

## Conventions

- **Agent modules** are flat files under `agents/` (e.g. `agents/coordinator.py`)
  exposing a module-level agent instance and a `if __name__ == "__main__"`
  worker entry point.
- **Tools** live under `tools/` and use the `@tool` decorator.
- **Configuration** is environment-driven; `laddr.yml` is the project manifest
  used by the CLI and agent manager.
- **Tests** are pytest modules mirroring the domain they cover.

## Generated vs hand-written

`my_agent_system/` is a scaffold produced by `laddr init` and then extended
(e.g. `agent_manager.py`, `deploy/`, production Compose). The framework itself
is `lib/laddr`. Understanding both is necessary: the framework defines
capabilities, while the demo shows a realistic wiring.
