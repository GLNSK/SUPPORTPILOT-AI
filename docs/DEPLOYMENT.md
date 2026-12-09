# Deployment Guide — SupportPilot AI

## 1. Production Prerequisites
- PostgreSQL 16 with `pgvector` extension enabled (`CREATE EXTENSION IF NOT EXISTS vector;`)
- Redis 7+ (for Celery broker, result backend, and distributed rate limiting)
- Python 3.12+ / Docker Engine & Docker Compose v2
- Strong random `SECRET_KEY` (64+ hex chars) and `RAZORPAY_WEBHOOK_SECRET`

## 2. Environment Configuration
Copy `.env.example` to `.env` and configure:
- `APP_ENV=production`
- `DEBUG=false`
- `COOKIE_SECURE=true` (when served over HTTPS)
- `DATABASE_URL=postgresql+asyncpg://...`
- `SYNC_DATABASE_URL=postgresql://...`
- `CELERY_TASK_ALWAYS_EAGER=false`
- `LLM_PROVIDER=gemini` (or `openai` / `ollama`) and `LLM_API_KEY=<secret>`

## 3. Database Migrations & Row-Level Security
Run Alembic migrations before starting the API:
```bash
alembic upgrade head
```
On PostgreSQL, `app/core/database.py` sets `app.current_org_id` per tenant request via `set_config('app.current_org_id', :org_id, true)` so Row-Level Security policies can enforce database-level isolation alongside ORM tenant filters.

## 4. Running via Docker Compose
```bash
docker compose up -d --build
```
Services started:
1. `postgres` (`pgvector/pgvector:pg16`)
2. `redis` (`redis:7-alpine`)
3. `backend` (FastAPI + Uvicorn)
4. `worker` (Celery worker for AI triage, KB indexing & notifications)
5. `frontend` (Nginx serving built React SPA & proxying `/api/*`)
