# Phase 11: Evaluation, browser tests, CI and deployment

**Goal:** show how well the system works, notice when something breaks, and run it anywhere.

## The concept

| Question | Tool |
|---|---|
| Does one function work? | Unit tests |
| Do API and database work together? | Integration tests |
| Does the whole app work for a user? | Browser tests, also called end-to-end tests |
| Are the results any good? | Evaluation |

Tests have a right answer. An LLM system also needs an **evaluation**, because a plan can be correct and still be bad.

## How it works

### Evaluation: `backend/scripts/evaluate.py`
It compares the agents with two simpler systems. Method, results and limits are in [EVALUATION.md](../EVALUATION.md).

### Browser tests: `frontend/e2e/`
Playwright opens a real browser and plays two members: register, negotiate, request a change, approve, give feedback.
It also checks that one member cannot see the other's memory.

The server is the real one, with a real database, but `backend/tests/e2e_server.py` replaces Gemini with a **scripted
AI**. A test that sometimes fails because an LLM answers differently is soon ignored.

### Production server: `backend/app/web.py`
In development, Vite passes `/api` on to FastAPI. In production, FastAPI does both jobs: `/api/...` is the API, and
everything else is the built React app. An address such as `/trips/7` is not a file, so the server sends `index.html`
and React Router shows the right page.

### Docker image: `Dockerfile`
It has two stages. The first uses Node to build the frontend. The second contains only Python and the finished files.
The app does not run as administrator, and `.dockerignore` keeps `.env` out of the image.

### CI: `.github/workflows/ci.yml`
**CI** (continuous integration) runs every check on each push: backend tests, frontend tests, browser tests and the
image build. It needs no Gemini key.

## Why these choices

| Choice | Why not the alternative |
|---|---|
| Scripted AI in browser tests | Real Gemini costs quota and changes its answers. Real answers are covered by the live tests and the evaluation. |
| Playwright | Cypress is also good, but Playwright handles several tabs in one test, and we need one tab per member. |
| One container for API and frontend | Two services need CORS or a proxy and must be deployed together anyway. |
| GitHub Actions | The code is already on GitHub. Jenkins needs its own server. |
| Labels written by hand | An LLM as judge is quicker, but may share the mistakes of the LLM it judges. |

## Run it

```powershell
# Browser tests (PostgreSQL must be running)
cd frontend
npx playwright install chromium   # once
npm run e2e

# Or use the installed Edge instead of downloading a browser
$env:E2E_CHANNEL = "msedge"; npm run e2e

# The production version, at http://localhost:8080
cd ..
docker compose --profile app up --build
```

## Deploy it

The image is tested on a local computer. **It has not been deployed to a public server.** That needs an account with
a hosting provider. Any provider works that runs one Docker container and offers PostgreSQL with **pgvector**.

1. Create the database. The migrations activate pgvector and create the tables when the container starts.
2. Create a web service from this repository. The provider finds the `Dockerfile`.
3. Set `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `JWT_SECRET` and
   `GEMINI_API_KEY` as secrets there. Use a new `JWT_SECRET`, not the one from your computer.
   For Google login and password reset, also set `APP_URL`, `GOOGLE_CLIENT_ID` and the `SMTP_*` values.
4. Set the health check to `/api/health` and run **exactly one instance**.

The [deployment guide](../DEPLOY.md) has every step for Render. Limits for logins, invitations and AI requests are in
`app/core/limits.py`. Also set a usage limit for the Gemini key, because anyone can register.

## Common errors

| Error | Cause and solution |
|---|---|
| `Executable doesn't exist` | Run `npx playwright install chromium`, or set `E2E_CHANNEL`. |
| `8020/api/health is already used` | An old test server is running. Stop it. |
| `set JWT_SECRET in .env` | Docker Compose reads the root `.env`. |
| `extension "vector" is not available` | The hosted database has no pgvector. Choose one that has. |
| Status 429 from Gemini | Too many requests in one minute. Wait. In the evaluation, raise `SECONDS_BETWEEN_CALLS`. |
| A browser test fails only in CI | Download `browser-test-traces` and open it with `npx playwright show-trace`. |

## Interview questions

**How do you test an application that uses an LLM?**
Python logic with normal tests, the full flow with a scripted LLM, and the quality with an evaluation on real answers.

**Is your multi-agent system better than one prompt?**
For our 8 groups, yes on safety: 0 unsafe plans against 3 to 4. It needs about 11 calls instead of 1. I would not
use it where a single answer is enough.

**What did the evaluation teach you?**
That one of my explanations was wrong, that feedback could weaken a dietary must, and that the negotiator's LLM adds
little to the score because the search already finds the best plan.

**Why not improve the prompt until the number is perfect?**
With 8 groups, I would fit the prompt to these groups and not to real ones. This is called overfitting.

**What is a multi-stage Docker build?**
One stage builds, and the final stage copies only the result. The image is smaller and contains fewer tools that an
attacker could use.

**What would you improve for real users?**
Rate limits, a job queue so that several servers can run, a larger catalogue, and an evaluation with real travellers.
