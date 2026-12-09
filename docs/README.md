# Laddr Documentation

This directory contains the complete technical documentation for **Laddr** — a
distributed, multi-agent framework for building, running, observing and
deploying LLM-powered agent systems.

The numbered documents below are the authoritative reference for the code in
this repository. They are derived directly from the source under
`lib/laddr/src/laddr`, the demo project under `my_agent_system/`, and the React
dashboard under `dashboard/`. Existing upstream guides (`getting-started.md`,
`api-reference.md`, `cli.md`, `agent-config.md`, `tool-config.md`,
`local-runtime.md`, `migrations.md`) are preserved alongside these files.

## Documentation index

| # | Document | Contents |
|---|----------|----------|
| 00 | [Project Overview](00_PROJECT_OVERVIEW.md) | What Laddr is, key capabilities, operating modes, quick facts |
| 01 | [Problem Statement & Objectives](01_PROBLEM_STATEMENT_AND_OBJECTIVES.md) | Motivation, goals, non-goals, success criteria |
| 02 | [System Architecture](02_SYSTEM_ARCHITECTURE.md) | Component architecture, runtime topology, diagrams |
| 03 | [Technology Stack](03_TECHNOLOGY_STACK.md) | Languages, frameworks, libraries, infrastructure |
| 04 | [Repository Structure](04_REPOSITORY_STRUCTURE.md) | Directory layout and file responsibilities |
| 05 | [Backend Architecture](05_BACKEND_ARCHITECTURE.md) | Core runtime, message bus, database, tools, storage |
| 06 | [Frontend Architecture](06_FRONTEND_ARCHITECTURE.md) | Dashboard structure, routing, state, API layer |
| 07 | [Data Flow & Execution](07_DATA_FLOW_AND_EXECUTION.md) | Request lifecycle, agent loop, delegation, persistence |
| 08 | [Core Algorithms](08_CORE_ALGORITHMS.md) | ReAct loop, deduplication, graph execution, reporting |
| 09 | [API Reference](09_API_REFERENCE.md) | REST and WebSocket endpoints and payloads |
| 10 | [AI / LLM Implementation](10_AI_ML_LLM_IMPLEMENTATION.md) | Providers, prompts, tools, MCP, tracing |
| 11 | [Dataset & Configuration](11_DATASET_AND_CONFIGURATION.md) | Configuration model, environment variables, data stores |
| 12 | [Setup & Installation](12_SETUP_AND_INSTALLATION.md) | Local install, CLI, demo project |
| 13 | [Deployment Guide](13_DEPLOYMENT_GUIDE.md) | Docker Compose, production mode, operations |
| 14 | [Testing & Quality Assurance](14_TESTING_AND_QUALITY_ASSURANCE.md) | Test suite, tooling, linting, what is verified |
| 15 | [Features & Capabilities](15_FEATURES_AND_CAPABILITIES.md) | Implemented, partial, experimental features |
| 16 | [Limitations & Future Scope](16_LIMITATIONS_AND_FUTURE_SCOPE.md) | Known constraints and roadmap |
| 17 | [Conclusion & Project Summary](17_CONCLUSION_AND_PROJECT_SUMMARY.md) | Summary of findings |

## Reading guide

- **New to the project** — start at [00](00_PROJECT_OVERVIEW.md), then
  [02](02_SYSTEM_ARCHITECTURE.md) and [12](12_SETUP_AND_INSTALLATION.md).
- **Operating Laddr** — see [11](11_DATASET_AND_CONFIGURATION.md),
  [13](13_DEPLOYMENT_GUIDE.md) and [09](09_API_REFERENCE.md).
- **Extending Laddr** — see [05](05_BACKEND_ARCHITECTURE.md),
  [08](08_CORE_ALGORITHMS.md) and [10](10_AI_ML_LLM_IMPLEMENTATION.md).
- **Evaluating maturity** — see [14](14_TESTING_AND_QUALITY_ASSURANCE.md),
  [15](15_FEATURES_AND_CAPABILITIES.md) and
  [16](16_LIMITATIONS_AND_FUTURE_SCOPE.md).

## Status legend

Throughout these documents, features are labelled:

- **Implemented** — present and wired into the runtime.
- **Partial** — present but limited or requiring extra setup.
- **Experimental** — code exists but is not production-hardened.
- **Planned** — mentioned or scaffolded but not implemented.

Documentation is descriptive of the repository at the time of writing. No
application source code was modified to produce these documents.
