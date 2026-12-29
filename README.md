# TravelSync AI

A multi-agent system that helps a group agree on a trip. Each member is represented by a
personal AI agent. The agents negotiate, and Python algorithms check budgets, constraints and
fairness before the group approves the final itinerary.

> **Status:** Phase 2 of 11 is complete: database tables, migrations, and user and group services.
> The agents are designed but not built yet. See the
> [roadmap](docs/ARCHITECTURE.md#7-development-roadmap).

## Tech stack

**In use:** Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL (pgvector image), Docker Compose

**Planned:** LangGraph, Gemini API, pgvector semantic memory, React + Vite

## Run locally

You need [Docker](https://docs.docker.com/get-docker/) and [uv](https://docs.astral.sh/uv/).

1. Copy `.env.example` to `.env` and set `POSTGRES_PASSWORD`.
2. Start the database and the API:

```bash
docker compose up -d --wait
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8001
```

3. Open http://localhost:8001/docs.

## Run the tests

From `backend`:

```bash
uv run pytest                         # all tests; needs the database
uv run pytest -m "not integration"    # no database needed
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md): agents, workflow, database and technology choices
- [Phase 1 notes](docs/phases/phase-01-setup.md): how the setup works, common errors, interview questions
- [Phase 2 notes](docs/phases/phase-02-database.md): tables, migrations, users and groups
