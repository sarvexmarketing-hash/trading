# Deployment Guide

## Option 1: Docker Compose (Recommended Full Stack)

Includes TimescaleDB (PostgreSQL 16), Redis 7, FastAPI backend, Celery worker, Celery beat scheduler, and Next.js 16 frontend.

```bash
cp .env.example .env
# Edit .env and set a strong 64-char SECRET_KEY
docker compose up -d --build
# Run bootstrap inside backend container to seed instruments, candles & initial models:
docker compose exec backend python -m app.bootstrap
```

- Frontend: `http://localhost:3000`
- Backend API & Swagger: `http://localhost:8000/docs`

## Option 2: Railway Deployment

`railway.toml` is pre-configured at the repository root for the FastAPI backend:
1. Provision **PostgreSQL** (or TimescaleDB) and **Redis** services in Railway.
2. Deploy Backend from `backend/Dockerfile` with environment variables:
   - `DATABASE_URL` (Railway Postgres connection string using `postgresql+psycopg://...`)
   - `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`
   - `SECRET_KEY` (cryptographically random 64+ hex characters)
   - `CORS_ORIGINS=["https://your-frontend-domain.up.railway.app"]`
   - `ALLOW_LIVE_EXECUTION=false`
3. Deploy Frontend from `frontend/Dockerfile` with `NEXT_PUBLIC_API_URL=https://your-backend-domain.up.railway.app/api/v1`.

## Database Backup Strategy

```bash
pg_dump "$DATABASE_URL" --format=custom --file="backup_$(date +%Y%m%d_%H%M%S).dump"
```
Schedule daily automated snapshots in Railway/managed Postgres and retain at least 7 daily + 4 weekly backups.
