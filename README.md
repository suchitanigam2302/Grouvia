# TravelSync AI

A multi-agent system that helps a group agree on a trip. Each member is represented by a
personal AI agent. The agents negotiate, and Python algorithms check budgets, constraints and
fairness before the group approves the final itinerary.

[![CI](https://github.com/suchitanigam2302/Grouvia/actions/workflows/ci.yml/badge.svg)](https://github.com/suchitanigam2302/Grouvia/actions/workflows/ci.yml)

- **Private agents.** Each agent knows only its own member's preferences, budget and past experiences.
- **Negotiation in rounds** with LangGraph: agents propose, object, ask and give up.
- **The LLM proposes, Python decides.** Every score, budget and schedule is calculated by code.
- **Fairness.** One unhappy member lowers the group score, and members who lost out before get priority.
- **Invitations by email.** Friends without an account get a link to join the group.
- **Approval by everyone.** A change request starts a new negotiation.

## Does it work?

We compared it with simpler systems on 8 test groups. *Unsafe* means that a plan contains something similar to a
member's bad experience.

| System | Unsafe plans | Accepted by all and safe | LLM calls |
|---|---|---|---|
| One prompt for everything | 4/8 | 2/8 | 1 |
| Search without AI | 4/8 | 4/8 | 0 |
| **Our agents** | **0/8** | **5/8** | 11 |

This is a small test that we wrote ourselves. The [evaluation](docs/EVALUATION.md) explains the method, the limits and
what we got wrong.

## Tech stack

Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL with pgvector, Gemini API,
LangGraph, React, Vite, plain CSS, Docker, Playwright, GitHub Actions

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

4. Open http://localhost:5174. Emails, such as password reset links, arrive in a local test inbox at
   http://localhost:8035. The Google button appears after you
   [set a client ID](docs/phases/login-google-and-reset.md#set-up-google-login). To play several members, use one browser tab for each. The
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

From `frontend`:

```bash
npm test                              # page tests with a fake API
npm run e2e                           # real browser, API and database; the AI is scripted
```

## Run the production version

```bash
docker compose --profile app up --build
```

Open http://localhost:8080. The [Phase 11 notes](docs/phases/phase-11-quality.md#deploy-it) explain how to deploy it.
It has not been deployed publicly.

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
- [Phase 11 notes](docs/phases/phase-11-quality.md): browser tests, evaluation, CI and deployment
- [Login notes](docs/phases/login-google-and-reset.md): Google login, password reset, invitations and their setup
- [Evaluation](docs/EVALUATION.md): comparison with simpler systems
