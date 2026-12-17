# SocialPilot AI — Technical Architecture

## 1. System Overview

SocialPilot AI is an AI-powered social media management platform built initially for small businesses in Nepal. It enables businesses to connect social channels, manage customer conversations from a unified inbox, automate replies and workflows using AI (with business-specific knowledge bases via RAG), schedule and publish content, track leads and customers, and monitor engagement analytics.

The system is designed as a **modular monolith** consisting of a **FastAPI (Python)** backend, a **React (TypeScript)** single-page frontend, **PostgreSQL (with pgvector)** for relational and vector storage, and **Redis + Celery** for asynchronous job processing and scheduled tasks.

---

## 2. Architecture Style

SocialPilot AI follows a **modular monolith** architecture:

- **Single FastAPI application** serving the REST API and Server-Sent Events (SSE) streams.
- **Single Celery worker codebase** (shared domain services, repositories, models, and AI pipelines with the API server).
- **Strict internal module boundaries** organized by business capability (`auth`, `business`, `team`, `social`, `inbox`, `ai`, `content`, `customers`, `analytics`, `knowledge`, `billing`, `platform`).
- **NOT microservices**: Avoids distributed transaction complexity, network serialization overhead, service-discovery boilerplate, and multi-repo deployment overhead while preserving clean internal boundaries that can be extracted later if scale demands it.

---

## 3. Technology Stack

### Frontend
- **Framework & Language**: React with TypeScript (`strict` mode enabled)
- **Build Tool**: Vite
- **Styling**: Tailwind CSS
- **Routing**: React Router
- **Server State & Caching**: TanStack Query
- **Forms & Validation**: React Hook Form + Zod
- **Data Visualization**: Recharts
- **Icons**: Lucide icons

### Backend
- **Language & Framework**: Python, FastAPI
- **Validation & Serialization**: Pydantic v2
- **ORM & Migrations**: SQLAlchemy 2.x (async with `asyncpg`), Alembic
- **API & Realtime**: REST APIs (`/api/v1`), Server-Sent Events (SSE) for realtime updates

### Database
- **Primary Store**: PostgreSQL with the `pgvector` extension for vector embeddings and semantic similarity search

### Background Processing
- **Broker / Cache / Rate-Limit Store**: Redis
- **Task Queue & Scheduler**: Celery (`worker` + `beat`)

### AI & Retrieval
- **LLM Layer**: Provider-agnostic LLM abstraction
- **Orchestration**: LangGraph for stateful multi-step agent/automation flows
- **Capabilities**: Retrieval-Augmented Generation (RAG), embeddings generation, structured outputs (Pydantic-validated), tool calling, policy enforcement, and evaluation

### Infrastructure & Cross-Cutting
- **Containerization**: Docker, Docker Compose
- **Configuration**: Environment-variable-driven configuration (`pydantic-settings`)
- **Object Storage**: Storage abstraction (local/S3-compatible) for media uploads and knowledge documents
- **Observability**: Structured JSON logging with request/task correlation IDs

> **Key Decision — Async SQLAlchemy + `asyncpg`**:
> We use async SQLAlchemy because FastAPI is natively async, and mixing synchronous database calls with `async def` routes leads to thread-pool exhaustion under load. `asyncpg` is the most performant async PostgreSQL driver in the Python ecosystem.

---

## 4. Backend Layering

The backend (`backend/app/`) enforces a strict unidirectional dependency hierarchy:

```text
api/          — Thin FastAPI routers. Parse input, call service, return schema. No business logic, no SQL.
schemas/      — Pydantic request/response models.
services/     — Business logic and orchestration. Own the transaction boundary.
repositories/ — All database access. Every query is tenant-scoped.
models/       — SQLAlchemy ORM models.
integrations/ — Social platform adapters, payment providers, storage, email.
ai/           — LLM abstraction, prompts, retrieval, policy engine, evaluation.
workers/      — Celery tasks and schedules.
core/         — Config, security, logging, dependencies, error handling, rate limiting.
utils/        — Small pure helpers.
```

### Layering Rules
1. **Routers (`api/`)** never import ORM `models/` directly or execute SQL; they depend on `schemas/`, `core/` dependencies, and `services/`.
2. **Services (`services/`)** coordinate domain workflows, enforce business invariants, emit events, call `integrations/` or `ai/`, and own database transaction boundaries (`commit` / `rollback`).
3. **Repositories (`repositories/`)** encapsulate all SQLAlchemy queries and require a `TenantContext` for tenant-owned entities.
4. **Integrations (`integrations/`)** isolate third-party APIs (Meta/Facebook/Instagram, WhatsApp, TikTok, payment gateways, object storage, SMTP/email) behind clean adapter interfaces.
5. **AI (`ai/`)** houses provider wrappers, prompt templates, RAG retrieval, guardrails/policy checks, and evals, decoupled from HTTP transport.

---

## 5. Request Flow

Every authenticated, tenant-scoped API request follows a deterministic pipeline:

1. **HTTP Request**: Client sends an HTTP request to FastAPI (`/api/v1/...`).
2. **Middleware**:
   - `RequestID` middleware assigns a UUID (`request_id`) to the request context and response headers.
   - `CORS` middleware validates allowed origins.
   - Security headers middleware attaches defensive HTTP headers (`HSTS`, `X-Content-Type-Options`, `X-Frame-Options`, `CSP`).
3. **Auth Dependency**: Validates the Bearer JWT access token (signature, expiration, token type) and loads the authenticated user.
4. **Tenant Dependency**: Resolves `business_id` from the `X-Business-ID` header, verifies active membership in `business_members`, and constructs `TenantContext(user_id, business_id, role, permissions)`.
5. **Permission Dependency**: Executes `require_permission("...")` to verify that the user's role permissions satisfy the endpoint requirement.
6. **Router (`api/`)**: Validates path, query, and JSON body inputs via Pydantic v2 schemas and invokes the target service method.
7. **Service (`services/`)**: Executes business logic, opens/manages the async DB transaction (setting the PostgreSQL RLS session variable), and calls one or more repositories/integrations.
8. **Repository (`repositories/`)**: Applies the tenant filter (`business_id`) and executes async SQLAlchemy queries via `asyncpg`.
9. **Response**: Service returns domain data/DTOs; the router serializes the Pydantic output schema to JSON and returns it with the `request_id`.

---

## 6. Multi-Tenancy Model

SocialPilot AI enforces **three-layer tenant isolation** so that cross-tenant data leakage is prevented even if one layer has a bug:

### Layer 1 — Request Context
- A FastAPI dependency resolves the authenticated `user_id` and reads the active `business_id` from the `X-Business-ID` HTTP header.
- It verifies that the user is an active member of that business in the `business_members` table and loads their role and effective permissions.
- It produces an immutable `TenantContext(user_id, business_id, role, permissions)`.
- `business_id` is **never accepted from the request body** to prevent IDOR / tenant spoofing.

### Layer 2 — Repository Layer
- A shared `BaseRepository` requires a `TenantContext` upon instantiation (or method call).
- Automatically appends `WHERE business_id = :ctx.business_id` to every `SELECT`, `UPDATE`, and `DELETE` statement on tenant-scoped models.
- Automatically sets `business_id = ctx.business_id` on `INSERT`.
- Makes it structurally impossible for application queries to omit the tenant filter.

### Layer 3 — PostgreSQL Row-Level Security (RLS)
- Defense in depth enforced directly by PostgreSQL.
- At the start of every database transaction, the backend executes:
  ```sql
  SET LOCAL app.current_business_id = '<uuid>';
  ```
- All business-owned tables have RLS enabled and policies enforcing `business_id = current_setting('app.current_business_id', true)::uuid`.
- **Migrations**: Alembic migrations run with a superuser/owner role that bypasses RLS for DDL changes.
- **Background Workers**: Celery tasks explicitly set `SET LOCAL app.current_business_id = '<uuid>'` per task transaction before executing repository queries.

---

## 7. Background Job Flow

Asynchronous, retryable, and scheduled workloads run via **Celery** backed by **Redis**:

1. **Enqueue**: A service or API endpoint enqueues a Celery task, passing `business_id` (and relevant resource IDs) as serializable arguments.
2. **Dequeue**: A Celery worker pulls the task from the Redis broker queue.
3. **Context Reconstruction**: The worker reconstructs a system/task `TenantContext` from `business_id` (verifying the business is active).
4. **RLS Initialization**: The worker opens an async DB session/transaction and sets `SET LOCAL app.current_business_id = '<uuid>'`.
5. **Execution**: The worker executes business logic through the same `services/` and `repositories/` used by the API.
6. **Completion & Notification**: Results are persisted in PostgreSQL, and realtime notifications are published (via Redis pub/sub → SSE stream) to connected clients.

### Celery Beat Schedules
Celery Beat triggers periodic maintenance and domain jobs:
- **Token refresh checks**: Proactively inspect and refresh expiring social OAuth tokens before failure.
- **Scheduled post publishing**: Poll and dispatch posts due for publication across connected social platforms.
- **Usage reset**: Reset monthly AI, message, and seat usage counters according to billing cycles.
- **Cleanup tasks**: Purge expired temporary uploads, stale sessions/refresh token families, and retention-expired logs.

---

## 8. Realtime Approach

Realtime server-to-client updates use **Server-Sent Events (SSE)** over HTTP/2.

### Why SSE over WebSockets
- **Simpler to implement and debug**: Standard HTTP semantics with native browser `EventSource` or `fetch` streaming support.
- **Proxy- and load-balancer-friendly**: Works reliably across standard reverse proxies, CDNs, and corporate firewalls without connection upgrade quirks.
- **Right-sized for our workload**: All client-to-server actions already go through REST endpoints; realtime is strictly server → client push (inbox updates, notifications, background job completions).
- **Graceful fallback & reconnection**: Built-in `Last-Event-ID` reconnection semantics.

### Scoping & Event Types
- Each SSE connection is authenticated and scoped to a single `business_id` (verified via `TenantContext`).
- Workers and services publish tenant-scoped events to Redis Pub/Sub channels (`sse:business:{business_id}`), which the FastAPI SSE endpoint forwards to connected clients.
- Core event types:
  - `new_message` — Incoming or outgoing inbox message persisted
  - `conversation_update` — Assignment, status change, tag, or AI handoff update
  - `notification` — User/team alert (mentions, failed post, token expiry warning)
  - `task_complete` — Completion of async operations (document indexing, bulk export, AI generation)

---

## 9. API Conventions

- **Versioning**: All endpoints are versioned under `/api/v1`.
- **Standard Error Format**:
  ```json
  {
    "error": {
      "code": "string",
      "message": "string",
      "details": {},
      "request_id": "uuid"
    }
  }
  ```
- **Pagination**:
  - **Cursor-based pagination** for large, time-ordered collections (e.g., inbox `messages`, `conversations`, activity logs).
  - **Offset-based pagination** for small, bounded admin or settings lists (e.g., team members, plans, billing invoices).
- **Standard List Envelope**:
  ```json
  {
    "items": [],
    "next_cursor": "...",
    "total": 42
  }
  ```
  *(Note: `next_cursor` is `null` when no more pages exist; `total` may be omitted or optional on high-volume cursor streams where exact counts are unnecessary.)*
- **Rate Limiting**:
  - Redis-backed sliding-window / token-bucket rate limiting.
  - Applied per-IP and per-user (and per-tenant where applicable).
  - Stricter thresholds on authentication endpoints (login, registration, password reset, token refresh).

---

## 10. Security Architecture

- **Password Hashing**: `Argon2id` with strong memory/time cost parameters.
- **Access Tokens**: Short-lived signed JWTs (**15-minute expiry**), stored **in-memory only** on the frontend (never in `localStorage` or `sessionStorage`).
- **Refresh Tokens**: Opaque cryptographically random tokens, stored **hashed** in the database, delivered via `HttpOnly`, `Secure`, `SameSite` cookies, with **token rotation and family-based reuse detection** (reusing an old token revokes the entire token family).
- **CSRF Protection**: Double-submit cookie pattern on cookie-authenticated endpoints (such as refresh and logout).
- **Social OAuth Tokens at Rest**: Encrypted using **AES-256-GCM** with versioned key identifiers to support seamless encryption key rotation.
- **CORS**: Strictly restricted to configured frontend origins.
- **Security Headers**: Applied on all responses — `Strict-Transport-Security` (HSTS), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Content-Security-Policy` (CSP).
- **Input Validation**: Strict Pydantic v2 schemas on every API endpoint; unknown fields rejected where appropriate.
- **Brute-Force Protection**: Redis-backed rate limiting paired with progressive account/IP lockout on repeated failed login attempts.

---

## 11. Module Boundaries

Each business domain module in `backend/app/` is self-contained with its own `models`, `schemas`, `services`, `repositories`, and `api` routes:

| Module | Responsibilities |
|---|---|
| `auth` | Authentication, user registration, JWT/refresh token lifecycle, password reset & management |
| `business` | Workspace creation and lifecycle, business profiles, brand voice & general settings |
| `team` | Team member management, email invitations, role definitions, RBAC permission checks |
| `social` | Social platform account connections, OAuth 2.0 flows, encrypted token management, webhooks |
| `inbox` | Unified omnichannel conversations, messages, assignment, routing, status workflows |
| `ai` | LLM provider integration, LangGraph agent workflows, RAG orchestration, automation rules, policy guardrails |
| `content` | Post authoring, media attachment, content calendar, scheduling, cross-platform publishing |
| `customers` | CRM contacts, lead capture/qualification, customer profiles, tags and notes |
| `analytics` | Social & inbox metrics ingestion, aggregation, dashboard reporting |
| `knowledge` | Knowledge base documents, chunking, embedding generation, `pgvector` indexing |
| `billing` | Subscription plans, usage metering/quotas, local/international payment integration, invoices |
| `platform` | Internal platform-admin functions, feature flags, health checks, system monitoring |

---

## 12. Data Flow Diagrams

### Request & Multi-Tenant Execution Flow

```mermaid
flowchart TD
    Client["React SPA Client"] -->|HTTP Request + Bearer JWT + X-Business-ID| MW["Middleware: RequestID, CORS, Security Headers"]
    MW --> Auth["Auth Dependency: Validate JWT & Load User"]
    Auth --> Tenant["Tenant Dependency: Verify business_members & Build TenantContext"]
    Tenant --> Perm["Permission Dependency: require_permission(...)"]
    Perm --> Router["API Router (api/): Validate Input via Pydantic v2"]
    Router --> Service["Service Layer (services/): Business Logic & Transaction Boundary"]
    Service -->|SET LOCAL app.current_business_id| Repo["Repository Layer (repositories/): BaseRepository Tenant Filter"]
    Service --> AI["AI / Integrations (ai/, integrations/)"]
    Repo -->|asyncpg| PG[("PostgreSQL + pgvector (RLS Enforced)")]
    Service -->|Enqueue Task with business_id| Redis[("Redis Broker / PubSub / Rate Limit")]
    Service -->|Return Domain Result| Router
    Router -->|JSON Response + Pydantic Output Schema| Client
```

### Background Worker & SSE Realtime Flow

```mermaid
flowchart LR
    API["FastAPI Service"] -->|Enqueue task + business_id| Redis[("Redis")]
    Beat["Celery Beat"] -->|Periodic schedule| Redis
    Redis -->|Deliver task| Worker["Celery Worker"]
    Worker -->|Reconstruct TenantContext & SET LOCAL RLS| PG[("PostgreSQL + pgvector")]
    Worker -->|Call external APIs / LLMs| Ext["Social APIs / LLM Providers"]
    Worker -->|Publish SSE event| Redis
    Redis -->|Pub/Sub sse:business:id| SSE["FastAPI SSE Endpoint"]
    SSE -->|EventSource stream| Client["React SPA Client"]
```

---

## 13. Deployment Architecture

### Development (`docker-compose.yml`)
A unified Docker Compose stack runs all core services locally:
- **`frontend`**: Vite dev server with hot module replacement (HMR).
- **`backend`**: FastAPI application served via `uvicorn` (with reload enabled).
- **`postgres`**: PostgreSQL image pre-bundled with the `pgvector` extension (`pgvector/pgvector`).
- **`redis`**: Redis server for Celery broker, rate limiting, and SSE pub/sub.
- **`celery-worker`**: Celery worker process running the shared backend codebase.
- **`celery-beat`**: Celery Beat scheduler process for periodic tasks.

### Production
- Runs the same hardened application containers (`frontend` built as static assets served via CDN/reverse proxy, `backend`, `celery-worker`, `celery-beat`) behind a TLS-terminating **reverse proxy** (supporting HTTP/2 for SSE).
- Backed by **managed PostgreSQL** (with `pgvector` enabled and automated backups) and **managed Redis**.
- Media and knowledge base files stored in an S3-compatible **object storage** service via the storage abstraction.
- Secrets and environment configuration injected via environment variables / secret manager.

---

## 14. Decisions Log

| Decision | Choice | Rationale |
|---|---|---|
| **DB access** | Async SQLAlchemy + `asyncpg` | Native async for FastAPI, avoids thread-pool exhaustion under concurrent load, highest performance Python PostgreSQL driver |
| **Realtime** | SSE over WebSocket | Simpler to implement and debug, proxy- and HTTP/2-friendly, sufficient for server → client push |
| **UUID type** | `gen_random_uuid()` (UUID v4) | Widely supported natively in PostgreSQL, `pgvector` compatibility, no time-ordering required in primary keys |
| **Soft deletion** | `deleted_at` column where needed | Businesses and conversations need recovery/auditability; messages remain immutable |
| **Pagination** | Cursor for time-series, offset for admin | Consistent performance on large/live datasets (inbox, logs); simplicity and total-page UX for small admin lists |
| **RLS Binding** | `SELECT set_config('app.current_business_id', :bid, true)` | Parameterized SQL-injection-safe transaction-local binding; combined with `app.current_user_id` and `app.invitation_token` so `FORCE ROW LEVEL SECURITY` stays enabled without breaking workspace discovery or invite acceptance |
| **Social Token Encryption** | Fernet (`cryptography`) with `key_id:ciphertext` | Authenticated encryption at rest with versioned key prefix for future key rotation |
| **Package Manager (Frontend)** | `npm` (`package-lock.json`) / `pnpm` in Docker | Compatible standard Node ecosystem; Docker uses `pnpm` or `npm` cleanly |
