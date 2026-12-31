# Grouvia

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
- **Plans can change.** Members can edit a trip or leave a group, and nobody can block it by staying silent.
- **Accounts.** Password or Google login, password reset by email, and limits on failed logins and AI use.

![Each agent proposes places for its own member](.github/images/negotiation.png)

![The final itinerary with times and costs](.github/images/itinerary.png)

## Does it work?

We compared it with simpler systems on 8 test groups. *Unsafe* means that a plan contains something similar to a
member's bad experience.

| System | Unsafe plans | Accepted by all and safe | LLM calls |
|---|---|---|---|
| One prompt for everything | 4/8 | 2/8 | 1 |
| Search without AI | 4/8 | 4/8 | 0 |
| **Our agents** | **0/8** | **5/8** | 11 |

This is a small test that we wrote ourselves, with one run per group. The code is in `backend/scripts/evaluate.py`.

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
   http://localhost:8035. The Google button appears after you set
   `GOOGLE_CLIENT_ID` in `.env`. To play several members, use one browser tab for each. The API has its own page at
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

Open http://localhost:8080. `render.yaml` contains the settings for Render.
