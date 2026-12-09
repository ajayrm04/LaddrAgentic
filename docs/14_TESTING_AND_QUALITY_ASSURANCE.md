# 14 — Testing & Quality Assurance

## 1. Test framework

The backend test suite uses **pytest**. Configuration lives in the root
`pyproject.toml` (pytest settings and shared tooling). Tests are located in
`lib/laddr/tests/` and the demo project has an additional test in
`my_agent_system/tests/`.

> This document describes the tests that exist. The documentation process did
> **not** execute the test suite, so no pass/fail claims are made here.

## 2. Test inventory

| File | Focus |
|------|-------|
| `lib/laddr/tests/test_auth.py` | Dashboard sessions, credential parsing, session tokens, rate limiter, client IP |
| `lib/laddr/tests/test_batch_endpoints.py` | Batch submission/endpoint behaviour |
| `lib/laddr/tests/test_blackboard_context.py` | Blackboard `ContextVar` propagation |
| `lib/laddr/tests/test_cli_add_agent.py` | CLI `add agent` scaffolding |
| `lib/laddr/tests/test_database_batches.py` | Database batch operations |
| `lib/laddr/tests/test_database_tracing.py` | Trace persistence and hierarchy |
| `lib/laddr/tests/test_llm_selection.py` | Provider/model selection and overrides |
| `lib/laddr/tests/test_report_endpoints.py` | Report REST endpoints |
| `lib/laddr/tests/test_reports.py` | Report derivation, validation, rendering, persistence |
| `my_agent_system/tests/test_agent_manager.py` | Local agent manager service |

### What the tests cover

- **Configuration and security:** parsing `LADDR_DASH_USERS`, constant-time
  credential checks, stateless token creation/verification, rate-limit windows,
  proxy-aware client IP resolution.
- **Persistence:** creating jobs/prompts/batches, recording task results,
  hierarchical traces, blackboard reads/writes.
- **Reports:** deterministic drafts, source extraction and matching, JSON
  parsing, draft validation, markdown/HTML rendering, report service storage
  and sharing.
- **LLM selection:** validating provider/model pairs, rejecting unknown
  providers, OpenRouter model-ID rules, per-agent overrides.
- **CLI:** generated agent files and configuration updates.
- **Agent manager:** create/remove agents and rebuild Compose safely.

### What is *not* covered by the committed tests

- End-to-end runs against a live LLM provider.
- Browser/frontend tests (no Playwright/Cypress suite in the repository).
- Load or concurrency tests for Redis Streams.
- Kafka bus behaviour.
- Full deployment smoke tests (some shell scripts exist in `deploy/` but are
  not pytest tests).

## 3. Running tests

```bash
# From the repository root (after uv sync)
uv run pytest

# Or directly
pytest lib/laddr/tests
```

The demo project's test can be run from `my_agent_system/`:

```bash
pytest tests
```

These commands assume dependencies are installed; they were not run as part of
writing this documentation.

## 4. Static analysis and formatting

The root `pyproject.toml` configures:

- **Ruff** — linting and formatting.
- **mypy** — static type checking.

Typical usage:

```bash
ruff check .
ruff format --check .
mypy lib/laddr/src
```

## 5. Continuous integration

The repository contains a `.github/` directory with workflow metadata. The
exact CI jobs are defined there; this documentation does not assert which
checks currently pass. Inspect `.github/` for the authoritative workflow
definitions.

## 6. Quality practices visible in the source

- **Defensive side effects:** report compilation, storage, tracing and MCP
  registration are wrapped so failures do not crash runs.
- **Input validation:** tool arguments are validated against generated schemas;
  configuration is validated by Pydantic.
- **Secret hygiene:** the API never logs database URLs; health checks expose
  component types only; the dashboard never receives provider keys.
- **Constant-time comparisons** for API keys and credentials.
- **Bounded prompts and histories** to limit token growth.
- **Cooperative cancellation** checked between iterations.
- **Retry with backoff** for transient LLM errors.
- **JSON sanitization** before persistence (`_sanitize_for_json`).

## 7. Known testing gaps

- No coverage report is committed.
- Frontend has TypeScript type checking but no automated UI tests.
- The production deployment scripts are operationally oriented, not asserted by
  CI in the repository.
- Provider integrations are tested through mocked/selection logic rather than
  live calls.

## 8. Interpreting test presence

A test file existing means the behaviour is considered important enough to
cover; it does not by itself prove current correctness. Treat the tests as the
starting point for verification, and run them in your environment before
relying on a specific behaviour.

## Related documents

- [15 — Features & Capabilities](15_FEATURES_AND_CAPABILITIES.md)
- [16 — Limitations & Future Scope](16_LIMITATIONS_AND_FUTURE_SCOPE.md)
