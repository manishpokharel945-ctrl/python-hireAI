# Dependencies & Version Pinning

All production and development dependencies for **SocialPilot AI** are pinned for deterministic builds and security hygiene.

## Backend (`backend/requirements.txt`)

| Package | Version | Purpose |
|---|---|---|
| `fastapi` | `0.115.5` | High-performance async REST API framework with OpenAPI generation |
| `uvicorn[standard]` | `0.32.1` | ASGI server for FastAPI |
| `python-multipart` | `0.0.17` | Form/file upload parsing for FastAPI |
| `sqlalchemy[asyncio]` | `2.0.36` | Async ORM and SQL toolkit (async chosen to avoid thread-pool exhaustion with FastAPI) |
| `asyncpg` | `0.30.0` | High-performance async PostgreSQL driver |
| `psycopg2-binary` | `2.9.10` | Sync PostgreSQL driver used by Alembic migrations |
| `alembic` | `1.14.0` | Database schema migrations |
| `pgvector` | `0.3.6` | PostgreSQL vector column support for RAG knowledge embeddings |
| `pydantic` | `2.10.2` | Strict request/response schema validation |
| `pydantic-settings` | `2.6.1` | Typed environment variable configuration |
| `email-validator` | `2.2.0` | RFC-compliant email validation for `EmailStr` |
| `pyjwt` | `2.10.1` | Short-lived JWT access token signing and verification |
| `argon2-cffi` | `23.1.0` | Memory-hard Argon2id password hashing |
| `cryptography` | `44.0.0` | Fernet (AES-128-CBC + HMAC-SHA256) encryption at rest for third-party social tokens |
| `celery[redis]` | `5.4.0` | Distributed background task worker and beat scheduler |
| `redis` | `5.2.1` | Caching, rate limiting, login lockout tracking, Celery broker/backend |
| `slowapi` | `0.1.9` | Redis-backed request rate limiting for FastAPI |
| `structlog` | `24.4.0` | Structured JSON logging with request ID contextvars |
| `python-json-logger` | `2.0.7` | JSON formatting for stdlib log streams |
| `httpx` | `0.28.1` | Async HTTP client for external integrations and API test suite |
| `python-slugify` | `8.0.4` | URL-safe slug generation for business workspaces |
| `python-dateutil` | `2.9.0` | Date/time parsing utilities |
| `pytest` | `8.3.4` | Test runner |
| `pytest-asyncio` | `0.24.0` | Async test execution |
| `pytest-cov` | `6.0.0` | Test coverage reporting |
| `aiosqlite` | `0.20.0` | Lightweight async SQLite driver for isolated unit/API tests |
| `ruff` | `0.8.2` | Fast Python linter and formatter |
| `mypy` | `1.13.0` | Static type checker for Python |

## Frontend (`frontend/package.json`)

| Package | Version | Purpose |
|---|---|---|
| `react` / `react-dom` | `^18.3.1` | Component UI library |
| `typescript` | `^5.6.3` | Strict static typing |
| `vite` | `^6.0.0` | Fast build tool and dev server |
| `tailwindcss` | `^3.4.15` | Utility-first styling with design tokens |
| `react-router-dom` | `^6.28.0` | Client-side routing and route guards |
| `@tanstack/react-query` | `^5.60.0` | Server-state caching, loading/error states, and mutations |
| `react-hook-form` | `^7.54.0` | Performant form state management |
| `@hookform/resolvers` | `^3.9.0` | Zod schema integration for React Hook Form |
| `zod` | `^3.23.8` | Runtime form and input schema validation |
| `lucide-react` | `^0.460.0` | Crisp, accessible SVG icon library |
| `recharts` | `^2.14.0` | Data visualization charts (used in Part 4 Analytics) |
| `react-hot-toast` | `^2.4.1` | Accessible toast notifications |
| `clsx` / `tailwind-merge` | `^2.1.1` / `^2.6.0` | Conditional and conflict-free Tailwind class merging |
| `eslint` | `^9.15.0` | Frontend linting |

## Dependency Audit Steps

Run periodically and in CI before releases:
```bash
# Backend security & vulnerability audit
pip install pip-audit
pip-audit -r backend/requirements.txt

# Frontend security audit
cd frontend && npm audit --audit-level=moderate
```
