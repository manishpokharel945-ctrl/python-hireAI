# Deployment

## Recommended pilot setup
- PostgreSQL 16 with pgvector
- Redis for broker, cache and realtime state
- Backend, worker and beat containers
- Frontend static build behind Nginx or Caddy
- Reverse proxy with HTTPS

## Startup
1. Copy `.env.example` to `.env` and replace every placeholder.
2. Generate Fernet and JWT secrets.
3. Run `docker compose up --build`.
4. Run `docker compose exec backend alembic upgrade head`.
5. Confirm `/health` and `/ready`.

PostgreSQL and Redis can be hosted as managed services. The application is not ready for production until real secrets, real Meta credentials, backups, TLS, monitoring and payment/legal decisions are completed.
