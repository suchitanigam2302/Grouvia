# TravelSync AI

A multi-agent system that helps a group agree on a trip. Each member is represented by a
personal AI agent. The agents negotiate, and Python algorithms check budgets, constraints and
fairness before the group approves the final itinerary.

> **Status:** Phase 4 of 11 is complete. One personal agent turns a member's own words into
> checked, priced trip proposals and remembers past trips. Negotiation between agents is not built
> yet. See the
> [roadmap](docs/ARCHITECTURE.md#7-development-roadmap).

## Tech stack

**In use:** Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL with pgvector, Gemini API,
Docker Compose

**Planned:** LangGraph, React + Vite

## Run locally

You need [Docker](https://docs.docker.com/get-docker/) and [uv](https://docs.astral.sh/uv/).

1. Copy `.env.example` to `.env` and set `POSTGRES_PASSWORD` and `GEMINI_API_KEY`.
2. Start the database and the API:

```bash
docker compose up -d --wait
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8001
```

3. Open http://localhost:8001/docs.

## Try the personal agent

From `backend`:

```bash
uv run python -m scripts.demo_personal_agent   # preferences to proposals
uv run python -m scripts.demo_memory           # needs the database; removes its data
```

Costs are approximate estimates in ₹, not live prices.

## Run the tests

From `backend`:

```bash
uv run pytest                         # needs the database
uv run pytest -m "not integration"    # no database needed
uv run pytest -m live                 # calls the real Gemini API
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md): agents, workflow, database and technology choices
- [Phase 1 notes](docs/phases/phase-01-setup.md): how the setup works, common errors, interview questions
- [Phase 2 notes](docs/phases/phase-02-database.md): tables, migrations, users and groups
- [Phase 3 notes](docs/phases/phase-03-personal-agent.md): catalogue, preferences and the personal agent
- [Phase 4 notes](docs/phases/phase-04-memory.md): embeddings, recall, privacy, and a measured fix
