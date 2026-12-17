# SocialPilot AI

An AI-powered social media management platform for small businesses — starting with the Nepal market (NPR currency, `Asia/Kathmandu` timezone, English & Devanagari UTF-8 support).

## Current Status

- **Part 1 (Milestones 1 & 2):** Foundation, Security Baseline, Design System, Authentication, Multi-Tenant Workspaces, RBAC, and Entitlement Scaffolding.
- **Part 2 (Milestone 3):** Social Integrations, Webhooks, and Unified Inbox.
- **Part 3 (Milestones 4 & 5):** AI Engine, Knowledge Base, Product Catalog, Content Studio, Approval Workflow, Scheduling, and Content Calendar.
- **Parts 4 (Milestones 6–7):** CRM, Analytics, and Billing (to be implemented in subsequent parts).

## Project Structure

```text
socialpilot-ai/
├── frontend/          # React 18 + TypeScript (strict) + Vite + Tailwind CSS
├── backend/           # FastAPI + SQLAlchemy 2.x (async) + Alembic + Celery
├── docker/            # Dockerfiles for backend and frontend
├── docs/              # Architecture, Database, API, RBAC, UI/UX, Checklist, Dependencies
├── docker-compose.yml # Full stack: frontend, backend, postgres (pgvector), redis, worker, beat
└── .env.example       # Documented environment variables template
```

## Quick Start (Docker Compose)

1. **Clone and configure environment:**
   ```bash
   cp .env.example .env
   ```
   Update `SECRET_KEY`, `JWT_SECRET_KEY`, and `TOKEN_ENCRYPTION_KEY` in `.env` (generate a Fernet key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`).

2. **Start all services (PostgreSQL + pgvector, Redis, Backend, Celery Worker, Celery Beat, Frontend):**
   ```bash
   docker compose up --build
   ```
   The backend automatically runs `alembic upgrade head` on startup.

3. **Seed development demo data (optional):**
   ```bash
   docker compose exec backend python -m app.seeds
   ```
   Creates the 3 subscription plans (`starter`, `growth`, `professional`) and clearly labelled `[DEMO]` user (`demo@socialpilotai.dev` / `demo1234`) + `[DEMO] Demo Business`.

4. **Access the app:**
   - Frontend: http://localhost:5173
   - Design System Preview (dev only): http://localhost:5173/dev/design-system
   - Backend API Docs (dev only): http://localhost:8000/docs
   - Health / Readiness: http://localhost:8000/health and http://localhost:8000/ready

## Local Development (Without Docker)

### Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## Running Tests & Quality Checks

### Backend
```bash
cd backend
pytest -v
ruff check app tests
mypy app
```
To run the PostgreSQL Row Level Security integration test against a real Postgres instance:
```bash
TEST_DATABASE_URL=postgresql+asyncpg://socialpilot:socialpilot_dev@localhost:5432/socialpilot pytest tests/integration/test_rls_postgres.py -v
```

### Frontend
```bash
cd frontend
npm run build   # Runs TypeScript strict check (tsc -b) + Vite production build
npm run lint    # Runs ESLint
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Database Design](docs/DATABASE.md)
- [API Architecture](docs/API_ARCHITECTURE.md)
- [RBAC & Permissions](docs/RBAC.md)
- [UI/UX Specification](docs/UI_UX_SPEC.md)
- [Dependencies](docs/DEPENDENCIES.md)
- [External Requirements & Risks](docs/EXTERNAL_REQUIREMENTS.md)
- [Implementation Checklist](docs/IMPLEMENTATION_CHECKLIST.md)
