# TravelSync AI

A multi-agent system that helps a group agree on a trip. Each member is represented by a
personal AI agent. The agents negotiate, and Python algorithms check budgets, constraints and
fairness before the group approves the final itinerary.

> **Status:** Phase 10 of 11 is complete. Every member of a group gets a personal agent with its own
> memory. The agents negotiate a shared plan in limited rounds with LangGraph. Python scores every
> plan, searches for the best compromise, and favours members who lost out on past trips. The result
> becomes a checked day-by-day itinerary that every member must approve. All of this works in
> the browser. Final evaluation and deployment are next. See the
> [roadmap](docs/ARCHITECTURE.md#7-development-roadmap).

## Tech stack

Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL with pgvector, Gemini API,
LangGraph, React, Vite, plain CSS, Docker Compose

## Run locally

You need [Docker](https://docs.docker.com/get-docker/), [uv](https://docs.astral.sh/uv/) and
[Node.js](https://nodejs.org/) 22 or newer.

1. Copy `.env.example` to `.env` and set `POSTGRES_PASSWORD`, `JWT_SECRET` and `GEMINI_API_KEY`.
2. Start the database and the API:

```bash
docker compose up -d --wait
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8001
```

3. In a second terminal, start the frontend:

```bash
cd frontend
npm install
npm run dev
```

4. Open http://localhost:5174. To play several members, use one browser tab for each. The
   [Phase 10 notes](docs/phases/phase-10-frontend.md) describe the full flow. The API has its own page at
   http://localhost:8001/docs.

## Try the agents

From `backend`:

```bash
uv run python -m scripts.demo_personal_agent   # preferences to proposals
uv run python -m scripts.demo_memory           # needs the database; removes its data
uv run python -m scripts.demo_group            # one agent per member, in parallel
uv run python -m scripts.demo_negotiation      # four agents negotiate one plan
uv run python -m scripts.demo_itinerary        # a plan becomes a day-by-day itinerary
```

Costs are approximate estimates in ₹, not live prices.

## Run the tests

From `backend`:

```bash
uv run pytest                         # needs the database
uv run pytest -m "not integration"    # no database needed
uv run pytest -m live                 # calls the real Gemini API
```

From `frontend`: `npm test` and `npm run lint`.

## Documentation

- [Architecture](docs/ARCHITECTURE.md): agents, workflow, database and technology choices
- [Phase 1 notes](docs/phases/phase-01-setup.md): how the setup works, common errors, interview questions
- [Phase 2 notes](docs/phases/phase-02-database.md): tables, migrations, users and groups
- [Phase 3 notes](docs/phases/phase-03-personal-agent.md): catalogue, preferences and the personal agent
- [Phase 4 notes](docs/phases/phase-04-memory.md): embeddings, recall, privacy, and a measured fix
- [Phase 5 notes](docs/phases/phase-05-parallel-agents.md): LangGraph, parallel agents and rate limits
- [Phase 6 notes](docs/phases/phase-06-negotiation.md): the negotiation loop, scoring, consensus and privacy
- [Phase 7 notes](docs/phases/phase-07-fairness.md): conflict resolution, fairness and measured improvements
- [Phase 8 notes](docs/phases/phase-08-itinerary.md): scheduling, travel time, feasibility checks and versions
- [Phase 9 notes](docs/phases/phase-09-api.md): login, background work, approvals and the API
- [Phase 10 notes](docs/phases/phase-10-frontend.md): React pages, hooks, polling and token storage
