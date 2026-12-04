# Getting Started — GEM Visitor Web Application (Windows 11 PowerShell)

This guide explains how to run the GEM Visitor Web Application from a fresh clone on **Windows 11** using **PowerShell**.

---

## Method A — Run Everything Using Docker (Preferred)

### 1. Install Required Software
Install **Docker Desktop for Windows** (includes `docker` and `docker compose`) and **Git**.

### 2. Clone the Repository
```powershell
git clone <your-repo-url> GEM
```

### 3. Navigate to the Project Directory
```powershell
cd D:\GEM
```

### 4. Create and Configure the Environment File
Copy the example environment file so Docker Compose and the backend can read it:
```powershell
Copy-Item deploy\env\.env.example deploy\env\.env
```

### 5. Environment Variables Explained
| Variable | Default / Example | Purpose |
| :--- | :--- | :--- |
| `POSTGRES_USER` | `postgres` | PostgreSQL username |
| `POSTGRES_PASSWORD` | `postgres` | PostgreSQL password |
| `POSTGRES_DB` | `gem_db` | PostgreSQL database name |
| `DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@db:5432/gem_db` | Async SQLAlchemy connection string (uses `db` service name inside Docker) |
| `VITE_API_URL` | `http://localhost:8000` | Backend URL used by the frontend |
| `APP_ENV` | `development` | Application environment (`development`, `demo`, `public`, `production`) |

### 6. Build the Containers
From `D:\GEM`:
```powershell
docker compose -f deploy/docker-compose.yml build
```
*Expected:* `db`, `back`, and `front` images build without errors.

### 7. Start PostgreSQL and Wait for It to Become Healthy
```powershell
docker compose -f deploy/docker-compose.yml up -d db
```
Check health:
```powershell
docker compose -f deploy/docker-compose.yml ps
```
*Expected:* `db` shows `(healthy)`.

### 8. Apply Database Migrations
```powershell
docker compose -f deploy/docker-compose.yml run --rm back alembic upgrade head
```
*Expected:* Alembic applies all migrations cleanly.

### 9. Start the Backend and Frontend
```powershell
docker compose -f deploy/docker-compose.yml up -d
```

### 10. Verify All Services Are Running
```powershell
docker compose -f deploy/docker-compose.yml ps
Invoke-RestMethod http://localhost:8000/health
```
*Expected:* `{"status": "ok"}`.

### 11. Open the Application
- **Frontend:** http://localhost:3000
- **Backend API Docs:** http://localhost:8000/docs

### 12. Stop and Restart Without Losing Data
- Stop containers (keeps `postgres_data` volume):
  ```powershell
  docker compose -f deploy/docker-compose.yml down
  ```
- Restart containers:
  ```powershell
  docker compose -f deploy/docker-compose.yml up -d
  ```
- View logs:
  ```powershell
  docker compose -f deploy/docker-compose.yml logs -f back
  ```

---

## Method B — Run Locally Without Docker

### 1. Install Required Software
- **Python 3.11+** (verified on Python 3.14)
- **Node.js 20+** and **npm 10+**
- **PostgreSQL 15+** (optional if running with default seed content mode)

### 2. Configure the Environment File
From `D:\GEM\back`:
```powershell
Copy-Item ..\deploy\env\.env.example .env
```
If using local PostgreSQL, update `DATABASE_URL` in `back\.env` to use `localhost` instead of `db`.

### 3. Set Up Python Virtual Environment & Install Backend Dependencies
From `D:\GEM\back`:
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .[dev]
```

### 4. Run Database Migrations (if using PostgreSQL)
From `D:\GEM\back`:
```powershell
alembic upgrade head
```

### 5. Start the Backend
From `D:\GEM\back`:
```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Verify: open http://localhost:8000/health (`{"status": "ok"}`).

### 6. Install Frontend Dependencies & Start Frontend
In a **second PowerShell window**, from `D:\GEM\front`:
```powershell
npm ci
npm run dev
```
Open http://localhost:3000 in your browser.

### 7. Stop Local Services
Press `Ctrl + C` in each PowerShell window.
