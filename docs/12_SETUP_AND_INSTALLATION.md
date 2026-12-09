# 12 — Setup & Installation

This guide covers installing Laddr as a library and running the bundled demo
project. Commands reflect the repository (`pyproject.toml`, `uv.lock`,
`lib/laddr/pyproject.toml`, `my_agent_system/`). They are instructions, not a
record of commands executed during documentation.

## 1. Prerequisites

| Requirement | Notes |
|-------------|-------|
| Python 3.10+ | The package uses modern union type hints |
| `uv` (recommended) or `pip` | `uv.lock` is committed |
| Docker + Docker Compose | Required for the demo stack and CLI `run dev` |
| Node.js 20+ (optional) | Only to build/run the dashboard outside Docker |
| Git | To clone the repository |

## 2. Install the library

### With uv (workspace)

From the repository root:

```bash
uv sync
```

The root `pyproject.toml` declares a `uv` workspace with `lib/laddr` as a
member, so this installs the framework and its development dependencies.

### With pip (editable)

```bash
pip install -e lib/laddr
```

### Verify

```python
import laddr
print(laddr.__version__)  # 0.9.6
```

## 3. Run an agent with no infrastructure

Laddr can run entirely in-process with the `noop` LLM, in-memory bus and
SQLite. Create a file:

```python
import asyncio
from laddr import Agent, AgentRunner, tool

@tool(name="echo", description="Echo the input")
def echo(text: str) -> str:
    return text

agent = Agent(
    name="assistant",
    role="Assistant",
    goal="Answer the user",
    backstory="A helpful assistant.",
    tools=[echo],
)

async def main():
    runner = AgentRunner()
    result = await runner.run(
        {"query": "Say hello", "stream": False},
        agent_name="assistant",
    )
    print(result)

asyncio.run(main())
```

With `LLM_BACKEND=noop` the model echoes prompts, which is useful for smoke
testing the plumbing.

## 4. Configure a real LLM

Set at least one provider key and select the backend. Example using Gemini:

```bash
export LLM_BACKEND=gemini
export GEMINI_API_KEY=...
export LLM_MODEL=gemini-2.5-flash
```

Or configure per agent:

```bash
export LLM_BACKEND_RESEARCHER=gemini
export LLM_MODEL_RESEARCHER=gemini-2.5-flash
```

Other providers: `openai`, `openrouter`, `anthropic`, `groq`, `grok`,
`ollama`, `http`. See [10 — AI / LLM Implementation](10_AI_ML_LLM_IMPLEMENTATION.md).

## 5. Use the CLI

The `laddr` command is installed with the package.

```bash
laddr --help
```

### Scaffold a project

```bash
laddr init myproject
cd myproject
```

`init` creates:

- `laddr.yml`, `.env`
- `docker-compose.yml`, `Dockerfile`, `requirements.txt`
- default `agents/coordinator.py` and `agents/researcher.py`
- `tools/web_tools.py`, `tools/communication_tools.py`
- `main.py`, `README.md`

### Add an agent or tool

```bash
laddr add agent summarizer --role "Summarizer" --goal "Summarize findings"
laddr add tool calculator --agent researcher
```

### Run the environment

```bash
laddr run dev            # stream logs
laddr run dev --build    # rebuild images first
laddr run dev --detach   # background
```

Services started by the generated Compose file:

- PostgreSQL (with pgvector in the demo)
- Redis
- MinIO / S3-compatible storage
- API server
- Agent workers
- Dashboard

### Run a single agent locally

```bash
laddr run agent researcher --inputs '{"query": "Latest AI news"}'
```

The command defaults to SQLite and an in-memory bus when `DATABASE_URL` and
`QUEUE_BACKEND` are not set.

### Other commands

```bash
laddr run pipeline pipeline.yml
laddr run replay <job_id> [--reexecute]
laddr prompt run researcher --input query="AI trends"
laddr prompt list
laddr logs researcher --follow
laddr ps
laddr scale researcher 3
laddr stop [--volumes]
laddr check
laddr infra
```

## 6. Run the bundled demo (`my_agent_system`)

The demo is already scaffolded. From `my_agent_system/`:

```bash
# 1. Copy or edit the environment
cp .env .env.local   # inspect and adjust values

# 2. Start the stack
laddr run dev
# or
docker compose up --build
```

Endpoints:

| Service | URL |
|---------|-----|
| Dashboard | http://localhost:5173 |
| API | http://localhost:8000 |
| API docs | http://localhost:8000/docs |
| Postgres | localhost:5432 |
| Redis | localhost:6379 |
| MinIO console | http://localhost:9001 |

The demo agents are `coordinator`, `researcher`, `analyst`, `summarizer`
(`my_agent_system/agents/`). They use Gemini by default and the demo web tools
(`web_search`, `scrape_url`, `extract_links`) which require `SERPER_API_KEY`.

## 7. Run the dashboard in development

```bash
cd dashboard
npm install
npm run dev
```

Vite serves on port 5173 and proxies `/api` and `/ws` to
`VITE_API_URL` (default `http://localhost:8000`). Start the API separately
(`python -m laddr.api.main`) or via Docker.

Production build:

```bash
cd dashboard
npm run build
```

## 8. Database initialization

The API calls `database.create_tables()` on startup, so no migration step is
required for a fresh database. Existing upstream docs (`migrations.md`) discuss
schema evolution; the runtime creates missing tables automatically.

## 9. Troubleshooting

| Symptom | Likely cause / fix |
|---------|--------------------|
| `401 Invalid or missing API key` | `LADDR_API_KEY` is set but the client did not send it |
| Dashboard redirects to `/login` | No valid session cookie; set `LADDR_DASH_USERS` and log in |
| `503` on `/api/health` | Database or message bus unreachable; check `DATABASE_URL` / `REDIS_URL` |
| Agents return `[NoOpLLM Echo]` | `LLM_BACKEND` is still `noop` |
| Web search returns an error | `SERPER_API_KEY` not set |
| Large responses fail | Configure object storage or lower the threshold |

## 10. Common environment snippets

**Minimal local**

```env
QUEUE_BACKEND=memory
DB_BACKEND=sqlite
DATABASE_URL=sqlite:///./laddr.db
LLM_BACKEND=noop
```

**Production-like**

```env
QUEUE_BACKEND=redis
REDIS_URL=redis://redis:6379
DB_BACKEND=postgres
DATABASE_URL=postgresql://laddr:...@postgres:5432/laddr
STORAGE_ENDPOINT=minio:9000
STORAGE_ACCESS_KEY=...
STORAGE_SECRET_KEY=...
STORAGE_BUCKET=laddr
LADDR_API_KEY=...
LADDR_DASH_USERS=admin:...
LADDR_SESSION_SECRET=...
```

See [13 — Deployment Guide](13_DEPLOYMENT_GUIDE.md) for the full production
procedure.
