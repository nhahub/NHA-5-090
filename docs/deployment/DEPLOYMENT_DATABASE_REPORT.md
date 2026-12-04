# Deployment & Database Technical Report

## 1. Final Deployment Architecture
- **Database (`db`):** `pgvector/pgvector:pg16` on port `5432`, persistent volume `postgres_data`, healthcheck via `pg_isready`.
- **Backend (`back`):** FastAPI (`deploy/back.Dockerfile`) on port `8000`, `depends_on: db (condition: service_healthy)`, reads `deploy/env/.env.example`.
- **Frontend (`front`):** React + Vite (`deploy/front.Dockerfile`) served on port `3000:80`, proxies `/api` to the backend (`VITE_API_PROXY_TARGET` / `http://localhost:8000` in dev).

## 2. Files Inspected & Created
- **Inspected:** `deploy/docker-compose.yml`, `deploy/env/.env.example`, `back/app/db.py`, `back/app/config.py`, `front/vite.config.ts`.
- **Created:** `docs/deployment/GETTING_STARTED.md`, `docs/deployment/DEPLOYMENT_DATABASE_REPORT.md`, `docs/testing/SMOKE_TEST_REPORT.md`.

## 3. Database & Migration Workflow
- Async SQLAlchemy engine in `back/app/db.py` (`settings.database_url`).
- Migrations managed via `alembic upgrade head` inside `back/`.
- Seed content (`seed_content.py`, `seed_places.py`, `seed_tours.py`) allows local and smoke-test execution without a live PostgreSQL instance.

## 4. Verification Status & Remaining Blockers
- **Backend smoke tests:** 5 / 5 passed.
- **Frontend smoke tests & build:** Verified via `vitest` and `npm run build`.
- **Docker Compose live execution:** **Not executed** on this host because `docker` is not installed in the current Windows environment.
