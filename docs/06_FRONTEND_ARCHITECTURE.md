# 06 — Frontend Architecture

The dashboard is a single-page application under `dashboard/`, built with React
18, TypeScript, Vite 5, TanStack Query and Tailwind. It is the authoring and
observability surface for a running Laddr API.

## 1. Entry point and bootstrap

- `dashboard/src/main.tsx` mounts `<App />` into the DOM and configures the
  React Query provider and router.
- `dashboard/src/App.tsx` defines the route tree and a `ProtectedRoute` wrapper
  that checks the server session before rendering any application page.

### Routing map (`App.tsx`)

| Path | Page | Notes |
|------|------|-------|
| `/login` | `Login` | Public |
| `/reports/shared/:token` | `SharedReport` | Public, token-authenticated share link |
| `/` | `Dashboard` | Protected |
| `/agents` | `Agents/List` | Protected |
| `/agents/:agentName` | `Agents/Detail` | Protected |
| `/playground` | `Playground` | Protected |
| `/playground-history` | `PlaygroundHistory` | Protected |
| `/playground-history/:promptId` | `PlaygroundDetail` | Protected |
| `/reports` | `Reports` | Protected |
| `/reports/:reportId` | `ReportDetail` | Protected |
| `/traces` | `Traces` | Protected |
| `/batches` | `Batches` | Protected |
| `/batches/:batchId` | `BatchDetail` | Protected |
| `/logs` | `Logs` | Protected |
| `/settings` | `Settings` | Protected |
| `/graphs` | `Graphs` | Protected |
| `/graphs/:graphId` | `GraphEditor` | Protected |

`ProtectedRoute` calls `getSession()`; while checking it renders a spinner, on
failure it redirects to `/login`.

## 2. Layout and navigation

- `components/Layout.tsx` composes the sidebar, header and page outlet.
- `components/Sidebar.tsx` renders grouped navigation:
  - **Build**: Dashboard, Agents, Playground, History, Graphs, Reports
  - **Observe**: Traces, Batches, Logs
  - **Manage**: Settings
  It supports collapse/expand, mobile overlay, user initials and logout.
- `components/Header.tsx` provides the top bar.

## 3. API layer

`lib/config.ts`:

- `getApiBaseUrl()` returns `''` so the browser uses same-origin requests and
  nginx/Vite proxies `/api/*`.
- `getWebSocketBaseUrl()` derives `ws://` or `wss://` from the current origin.
- `getApiDocsUrl()` points at `/api/docs`.

`lib/api.ts` creates a single Axios instance:

```ts
export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: { 'Content-Type': 'application/json' },
  withCredentials: true,
});
```

The response interceptor redirects to `/login` on `401` responses from
non-auth endpoints and clears the locally cached username.

## 4. Authentication model

`lib/auth.ts`:

- `login(username, password)` posts to `/api/auth/login`; the server sets an
  HttpOnly cookie. Only the username is stored in `localStorage` for display.
- `logout()` posts to `/api/auth/logout` and clears local state.
- `getSession()` calls `/api/auth/session` to validate the cookie.
- `getCurrentUser()` is a **display-only** helper and is never used for access
  control.

The browser never receives the backend API key. The dashboard's nginx injects
it when proxying to the API (see [13 — Deployment Guide](13_DEPLOYMENT_GUIDE.md)).

## 5. Server-state management

`lib/queries/` contains one module per domain, each exporting TanStack Query
hooks:

| Module | Domain |
|--------|--------|
| `agents.ts` | Agent list and detail |
| `agentTools.ts` | Agent tool metadata |
| `batches.ts` | Batch list and detail |
| `health.ts` | API health |
| `jobs.ts` | Jobs |
| `llm.ts` | LLM provider catalogue |
| `metrics.ts` | Metrics |
| `playground.ts` | Prompt submission and status |
| `prompts.ts` | Prompt queries |
| `reports.ts` | Report queries and share |
| `traces.ts` | Trace queries and grouping |

This isolates network access from components and makes cache invalidation
explicit.

## 6. Real-time updates

`lib/hooks/useWebSocket.ts` wraps browser WebSocket connections with reconnect
logic. It is used by pages that subscribe to:

- `/ws/prompts/{prompt_id}` — live hierarchical trace spans for a prompt run.
- `/ws/batches/{batch_id}` — live trace updates for a batch.
- `/ws/events` — generic event stream.
- `/ws/logs/{container_name}` — container log tail.

`lib/hooks/useAgentsAndToolsLoading.ts` coordinates loading state for
agent/tool metadata.

## 7. Pages and features

| Page | Purpose |
|------|---------|
| `Dashboard` | Overview metrics and recent activity |
| `Login` | Session login form |
| `Agents/List` | Discovered/registered agents |
| `Agents/Detail` | Agent metadata, tools and chat |
| `Playground` | Submit a prompt to an agent, choose provider/model, stream traces |
| `PlaygroundHistory` | Past prompt executions |
| `PlaygroundDetail` | Detailed trace view for one prompt |
| `Reports` | List generated cited reports |
| `ReportDetail` | Rendered report, sources, downloads, share |
| `SharedReport` | Public read-only report via share token |
| `Traces` | Global trace explorer |
| `Batches` | Batch submission and list |
| `BatchDetail` | Per-task results and live traces |
| `Logs` | Container selection and log streaming |
| `Settings` | Runtime/health configuration display |
| `Graphs` | Graph list |
| `GraphEditor` | React Flow DAG editor and run controls |

### Shared components

- `BlackboardPanel.tsx` / `BlackboardRunView.tsx` — display job-scoped shared
  state.
- `ReportView.tsx` — shared report rendering used by detail and shared pages.
- `LoadingOverlay.tsx`, `ui/index.tsx` — layout/primitives.

## 8. Styling

Tailwind is configured in `tailwind.config.js` with a custom design system
described in `dashboard/DESIGN-SYSTEM.md`. Tokens such as `bg-canvas`,
`text-ink`, `border-line`, `surface-*`, `primary-*` and `danger` are used
throughout components. `index.css` holds base styles and animations.

## 9. Build and serving

- `vite.config.ts` runs the dev server on `0.0.0.0:5173` and proxies `/api` and
  `/ws` to `VITE_API_URL` (default `http://localhost:8000`).
- Production builds output to `dist/` and split `vendor` and `charts` chunks.
- `Dockerfile.prod` is a multi-stage build: Node builds the app, nginx serves
  the static files and proxies API/WebSocket traffic.
- `nginx.conf.template` is processed by `docker-entrypoint.sh` with `envsubst`
  so the API host/port and auth settings can be injected at runtime.

```mermaid
flowchart LR
    U[Browser] --> N[nginx :5173]
    N -- static --> D[dist/ assets]
    N -- /api/ --> A[api:8000]
    N -- /ws/ --> A
    A --> DB[(Database)]
    A --> B[(Bus)]
```

## 10. Frontend ↔ backend contract

- All REST calls are relative (`/api/...`) and rely on the session cookie.
- All WebSocket calls use the same origin and the session cookie.
- Errors: `401` triggers re-login; other errors surface in the UI.
- Provider/model choices are validated server-side by
  `core/llm_catalog.validate_selection` before a run is created.

## 11. Not present / limitations

- No client-side state library beyond TanStack Query and React state.
- No offline mode or service worker.
- No end-to-end test suite in the repository; the test suite targets the
  backend (`lib/laddr/tests`).
- The dashboard depends on the API being reachable at the same origin or a
  configured dev proxy.
