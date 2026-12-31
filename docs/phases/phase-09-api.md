# Phase 9: Web API, login and approvals

**Goal:** everything built so far is available over HTTP, with login, background negotiation and group
approval. The React interface comes in Phase 10.

## The concept

```
request ─> route (app/api) ─> service (app/services) ─> database
              │                     │
        who is asking?        is it allowed?
```

Routes stay thin: they read the input, call one service and return the result. All rules live in services,
so they also apply outside the API.

## How the code works

### Login: `app/api/auth.py` and `app/core/security.py`
1. The user sends an email and password. The server compares the password with the Argon2 hash.
2. The server returns a **JWT**, a signed text that contains the user ID and an expiry time.
3. The client sends it with every request: `Authorization: Bearer <token>`.

The token is **signed, not encrypted**: anyone can read it, but only someone with `JWT_SECRET` can create one.

Two details worth knowing:
- Wrong email and wrong password give the same answer, and both check a hash. Otherwise the answer or its
  speed would reveal who is registered.
- The code names the allowed algorithm. Otherwise an attacker could send a token with algorithm `none`.

### Authentication and authorization
- **Authentication** (who are you?) happens in `get_current_user`. A test checks that every private route
  answers 401 without a token.
- **Authorization** (may you do this?) happens in the services. Outsiders get 404, not 403, so they cannot
  find out which trips exist.

### Background negotiation
A negotiation takes 20 to 60 seconds, too long for one request.

1. `POST /trips/{id}/negotiation` checks the trip, marks it as `negotiating` and answers **202 Accepted**.
2. FastAPI runs the negotiation in the background, with its own database session.
3. Each agent message is saved when it arrives. `GET /trips/{id}/negotiation` shows the progress. Asking again
   and again is called **polling**.

If the server stops during a negotiation, the next start marks it as failed so it can be retried. **This assumes
one server process.** With several, a restart of one would cancel the work of the others. A job queue would solve
that, but it is not needed here.

### Approvals: `app/services/approvals.py`
- A decision names a `version_id`. If the itinerary has changed in the meantime, the server answers 409.
- **Rejected activities** are left out of the next negotiation.
- **Written feedback** goes through the Preference Analyzer and becomes preferences for this trip only. It
  changes the scores, instead of being a hint that an LLM may ignore. (Phase 11 fixed two mistakes here.)
- When everyone has answered and someone wants changes, a new negotiation starts automatically.

**A race condition.** If the last two members approve at the same moment, each request could still see the other
as pending, and the trip would never be finalized. `SELECT ... FOR UPDATE` locks the trip row, so the second request
waits for the first. A test does this with two real connections, and fails if the lock is removed.

### Errors: `app/api/errors.py`
Services raise business errors, and one file translates them into status codes: 404, 403, 409 or 503.

## A privacy bug the tests caught
When an agent failed, its raw error message was saved and shown to the whole group. Such a message can quote the
LLM's answer, which may contain private memories. A test with a fake "secret" error found it. Now the group sees one
fixed sentence, and details go only to the server log.

## Why these choices

| Choice | Why not the alternative |
|---|---|
| JWT | Server sessions also work and are easier to cancel, but need a lookup table. A JWT cannot be cancelled before it expires, so ours lasts 12 hours. |
| `BackgroundTasks` | Celery with Redis survives restarts, but adds two services to run and explain. |
| Polling | WebSockets are faster but need connection handling. A request every second or two is enough here. |
| Separate view models | Returning database models could expose a field such as `password_hash` by accident. |
| 404 for outsiders | 403 would confirm that the trip exists. |

## Known limits
- Registration does not verify the email. A public service needs this. Limits for login attempts came later
  (`app/core/limits.py`).
  Password reset and Google login came later: see [Login notes](login-google-and-reset.md).
- Any member can start a negotiation, which uses Gemini quota.

## Run it

1. Set `JWT_SECRET` in `.env`. To create a value:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

2. From `backend`:

```powershell
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8001
```

### Try the full flow at http://localhost:8001/docs
1. `POST /auth/register` twice, for two fictional members.
2. Click **Authorize** and log in. Enter the email in the `username` field.
3. `POST /groups`, then `POST /groups/{group_id}/members` with the second email.
4. `POST /groups/{group_id}/trips`.
5. `POST /me/preferences/analyze` with free text, then send the result to `PUT /me/preferences`.
6. `PUT /trips/{trip_id}/budget`.
7. Log in as the second member and repeat steps 5 and 6.
8. `POST /trips/{trip_id}/negotiation`, then call `GET` on the same path a few times.
9. If the status is `planning`, there was no consensus: use `POST /trips/{trip_id}/alternatives/0`.
10. `GET /trips/{trip_id}/itinerary`, then `POST .../itinerary/decision` as each member.

**In Postman:** choose *Import* and enter `http://localhost:8001/openapi.json` while the server runs. It creates a
request for every route. Set the token under *Authorization > Bearer Token*.

**Try this:** remove `.with_for_update()` in `approvals.py` and run `uv run pytest tests/test_approval_race.py`.
Then restore it.

## Common errors

| Error | Cause and solution |
|---|---|
| `jwt_secret: Field required` at startup | Set `JWT_SECRET` with at least 32 characters. |
| 401 on every request | The token is missing or expired, or `JWT_SECRET` changed. Log in again. |
| 422 | The input is invalid. The answer names the field. |
| 409 `still need to set a budget` | Every member needs a budget first. |
| 409 when approving | The itinerary changed. Load it again. |
| 503 | Gemini did not answer. The reason is in the server log. |

## Interview questions

**What is a JWT?**
A signed token with claims such as the user ID and expiry. The server checks the signature and needs no session table.

**What is the difference between authentication and authorization?**
Authentication proves who you are. Authorization decides what you may do.

**Why return 202 instead of 200?**
202 means "accepted, but not finished". The client checks the progress with GET.

**What happens if the server crashes during a negotiation?**
At startup, unfinished negotiations are marked as failed and members can retry. For several servers I would use a job
queue.

**How did you handle two approvals at the same time?**
With a row lock on the trip. I proved it with a test that uses two real connections and fails without the lock.

**How does user feedback influence the next plan?**
Rejected activities are excluded. Text becomes structured, trip-specific preferences, which change the scores.

**How do you make sure no route is left unprotected?**
A test reads all routes from the OpenAPI schema and expects 401 without a token. New routes are included automatically.
