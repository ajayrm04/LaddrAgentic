# 03 — Technology Stack

## Overview

| Area | Technology |
|------|------------|
| Backend language | Python (3.10+; `from __future__ import annotations` throughout) |
| API framework | FastAPI + Uvicorn |
| Data validation | Pydantic v2, pydantic-settings |
| ORM | SQLAlchemy |
| Async | `asyncio` |
| CLI | Click + Rich |
| Frontend | React 18, TypeScript, Vite 5 |
| Frontend data | TanStack Query 5, Axios |
| Styling | Tailwind CSS 3.4, custom design tokens |
| Graphs (UI) | React Flow (`reactflow`) |
| Charts (UI) | Recharts |
| Message bus | Redis Streams (primary), in-memory, Kafka (experimental) |
| Database | SQLite (default), PostgreSQL (production) |
| Object storage | S3-compatible (AWS S3, MinIO) or in-memory |
| Cache | In-memory or Redis |
| LLM providers | OpenAI, OpenRouter, Anthropic, Gemini, Groq, Grok/xAI, Ollama, generic HTTP |
| Tool protocol | MCP (Model Context Protocol) over stdio/HTTP/SSE |
| Tracing | Internal DB traces; optional Langfuse |
| Packaging | uv workspace + `pyproject.toml`; pip `requirements.txt` in demo |
| Containers | Docker, Docker Compose |
| Docs site | MkDocs Material |

## Backend dependencies

The library declares its package metadata in
`lib/laddr/pyproject.toml`; the root `pyproject.toml` configures the `uv`
workspace and tooling. The demo project pins runtime packages in
`my_agent_system/requirements.txt`. Notable libraries used by the source:

| Library | Use |
|---------|-----|
| `fastapi` | HTTP/WebSocket API (`api/main.py`) |
| `uvicorn` | ASGI server entry point |
| `pydantic` / `pydantic-settings` | Config models and env parsing |
| `sqlalchemy` | ORM models and DB access (`core/database.py`) |
| `redis` (async) | Redis Streams bus and optional cache |
| `aiohttp` (with optional `httpx` fallback) | HTTP calls in LLM backends and MCP transports |
| `aiokafka` | Kafka bus (experimental, optional) |
| `google-generativeai` | Gemini backend (optional) |
| `anthropic` | Anthropic backend (optional) |
| `openai` | OpenAI-compatible backend (optional) |
| `minio` | S3-compatible storage client (optional) |
| `click` | CLI command structure |
| `rich` | CLI console output |
| `PyYAML` | Project/pipeline YAML |
| `langfuse` | Optional external tracing |
| `python-dotenv` | `.env` loading in demo agents |

Dependencies are largely **optional at import time**: modules import provider
SDKs lazily so that the framework runs with only the base dependencies and a
`noop` LLM.

## Frontend dependencies

From `dashboard/package.json`:

| Package | Version | Purpose |
|---------|---------|---------|
| `react` / `react-dom` | 18.3 | UI runtime |
| `react-router-dom` | 6.22 | Client routing |
| `@tanstack/react-query` | 5.22 | Server-state caching |
| `axios` | latest 1.x | HTTP client |
| `tailwindcss` | 3.4 | Styling |
| `reactflow` | 11.11 | Graph editor |
| `recharts` | 2.12 | Metrics charts |
| `lucide-react` | latest | Icons |
| `js-cookie` | latest | Cookie read helpers |
| `date-fns` | latest | Date formatting |
| `clsx` | latest | Conditional class names |
| `vite` / `@vitejs/plugin-react` | 5 | Dev server and build |
| `typescript` | 5 | Type checking |

## Infrastructure

### Redis Streams

Used for the production message bus. Tasks are appended to per-agent streams and
consumed via consumer groups, giving at-least-once delivery and horizontal
scaling. Redis can also back the rate limiter and cache.

### PostgreSQL

Optional production database. The generated Compose stack uses
`postgres:16-alpine`; pgvector is referenced by the project README for the demo
stack. The framework's own schema is plain SQLAlchemy without vector columns.

### MinIO / S3

Used for artifact storage and large-response offload. The Compose stack runs a
MinIO-compatible image; AWS S3 is supported via `STORAGE_*` variables.

### Langfuse

Optional external tracing backend. When configured (`LANGFUSE_ENABLED` plus
keys), spans are emitted to Langfuse; otherwise traces are written to the
database.

## Language and style conventions

- Python modules use `from __future__ import annotations` and modern type
  hints (`str | None`).
- The public API is re-exported from `laddr/__init__.py`; internal modules live
  under `laddr.core`.
- Frontend code is TypeScript with functional React components and hooks.
- Configuration is environment-first; `.env` files are supported through
  pydantic-settings.

## Tooling configuration

The root `pyproject.toml` contains workspace and quality settings:

- **uv workspace** with `lib/laddr` as a member.
- **Ruff** for linting and formatting.
- **mypy** for static typing.
- **pytest** configuration for the test suite in `lib/laddr/tests`.

## Versioning

`laddr.__version__ = "0.9.6"`. The FastAPI app reports this version at `/` and
`/api/health`, and the CLI exposes it via `laddr --version`.

## Why this stack

- **FastAPI** provides async REST and native WebSockets, which the live
  trace/log streams require.
- **SQLAlchemy** lets the same schema run on SQLite (zero-config local) and
  PostgreSQL (production).
- **Redis Streams** offer durable, consumer-group-based work distribution
  without a heavyweight broker.
- **Pydantic settings** make every backend selection an environment variable,
  enabling the same image in dev and prod.
- **React + TanStack Query** give a responsive dashboard with cache-aware
  polling and WebSocket updates.
