# GEM PostgreSQL Database Setup

## 1. Selected PostgreSQL Setup
- **PostgreSQL 16** (`PostgreSQL.PostgreSQL.16` via `winget`) for native Windows 11 execution without Docker or WSL.

## 2. Database & User Configuration
- **Database name:** `gem_db`
- **Username:** `gem_user` (or `postgres` for local dev)
- **Required extensions:** `vector` (`pgvector`), `pg_trgm`
- **Environment file:** `back\.env` (untracked; never commit real passwords):
  ```env
  DATABASE_URL=postgresql+asyncpg://postgres:<your-password>@localhost:5432/gem_db
  CONTENT_RETRIEVAL_BACKEND=postgres
  ```

## 3. Initialize, Migrate & Verify (PowerShell)
From `D:\GEM\back`:
```powershell
# 1. Apply all Alembic migrations
alembic upgrade head

# 2. Start the FastAPI backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## 4. Stop & Restart PostgreSQL Service
```powershell
Stop-Service postgresql-x64-16
Start-Service postgresql-x64-16
```
