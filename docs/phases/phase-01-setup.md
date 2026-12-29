# Phase 1: Project setup

**Goal:** a running API that can reach a real database, with tests. There are no agents yet.

## The concept

```
browser / Postman  ->  FastAPI (port 8001)  ->  PostgreSQL in Docker (port 5433)
```

Every later phase depends on this path. Proving it first means that when an agent fails in
Phase 3, we already know that settings and the database are not the cause.

## How each file works

### `docker-compose.yml`: the database
- `pgvector/pgvector:pg17` is PostgreSQL 17 with the pgvector extension available.
- `127.0.0.1:5433:5432` means port 5433 on your computer leads to port 5432 in the container.
  `127.0.0.1` keeps the database private to your computer.
- `db_data` is a volume. Data survives when the container is deleted.
- `:?` makes Compose stop with a clear message when a variable is missing.

### `app/core/config.py`: settings
- `BaseSettings` reads environment variables and validates them. `POSTGRES_PORT=abc` fails
  immediately instead of causing a confusing error later.
- Username, password and database name have no default, so a missing value stops the app.
- `SecretStr` prints `**********`, so the password does not end up in logs by accident.
- `URL.create` escapes characters such as `@`, which would break a hand-built URL.
- `@lru_cache` means the file is read once.

### `app/db/session.py`: connections
- The **engine** manages a pool of reusable connections. The app has one.
- A **session** is one unit of work. Each request gets its own.
- `get_db` uses `yield`: code before it runs before the request, and the `with` block closes
  the session afterwards, even after an error.

### `app/api/health.py`: health checks
- `/health` answers "is the API running?" and does not touch the database.
- `/health/db` runs `SELECT 1`. On failure it returns 503. The details go to the server log,
  not to the client, because they can reveal host names.
- `Depends(get_db)` is **dependency injection**: FastAPI passes in the session. Tests use this
  to swap in a broken session without stopping the real database.

## Why these choices

| Choice | Why not the alternative |
|---|---|
| Settings class | `os.getenv()` returns unvalidated strings, or `None` when missing. |
| Synchronous SQLAlchemy | Async is useful with very many simultaneous connections. Here it adds complexity for little gain. |
| `uv` | `pip` works, but `uv.lock` records the exact version of every package. |
| No LangGraph or Gemini packages yet | They are added in the phase that uses them. |

## Run it

From the repository root, in PowerShell:

```powershell
Copy-Item .env.example .env      # skip if .env exists; then set POSTGRES_PASSWORD
docker compose up -d --wait

cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8001
```

**Expected output**

| Open | Result |
|---|---|
| http://localhost:8001/health | `{"status":"ok"}` |
| http://localhost:8001/health/db | `{"status":"ok","database":"connected"}` |
| http://localhost:8001/docs | Interactive API documentation |

Run the tests from `backend`:

```powershell
uv run pytest                          # all tests; the database must be running
uv run pytest -m "not integration"     # fast tests only; no database needed
```

**Try this:** run `docker compose stop db`, then open `/health` and `/health/db`. The first
still works and the second returns 503. Start it again with `docker compose up -d --wait`.

## Common errors

| Error | Cause and solution |
|---|---|
| `set POSTGRES_PASSWORD in .env` | `.env` is missing or the password is empty. |
| `port is already allocated` | Another program uses the port. Change `POSTGRES_PORT` in `.env`. |
| `password authentication failed` | The password changed after the volume was created. PostgreSQL only reads it the first time. Restore the old password. `docker compose down -v` also fixes it but **deletes all data**. |
| `No module named 'app'` | Run the command from the `backend` folder. |
| `/health/db` returns 503 | Check that `docker compose ps` shows the database as healthy. |

## Interview questions

**Why keep secrets in environment variables?**
Code is shared and Git keeps history, so a committed key stays exposed even after it is deleted.
Environment variables also allow different values on each machine without code changes.

**What is the difference between an engine and a session?**
The engine is shared by the whole app and manages the connection pool. A session is short-lived
and tracks the work and transaction of one request.

**Why use a connection pool?**
Opening a PostgreSQL connection involves a network handshake and login. A pool reuses open ones.

**What is dependency injection and how did it help you?**
A function receives what it needs instead of creating it. I could test the database failure path
by replacing one dependency.

**Why have two health endpoints?**
They separate "the process is down" from "the process works but its database does not". Restarting
the API helps with the first but not the second.

**What is the difference between a unit and an integration test?**
A unit test checks one part in isolation. An integration test checks real parts together, here
the API and PostgreSQL.

**Why not use async everywhere?**
FastAPI runs synchronous routes in a thread pool, so one slow query does not block the others.
Async would help at much higher concurrency, but makes code and debugging harder.
