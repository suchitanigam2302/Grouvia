# Phase 2: Database, users and groups

**Goal:** all 13 tables exist, and Python services can register users, create groups and add
members. There are no HTTP endpoints for this yet (Phase 9) and no agents (Phase 3).

## The concept: three layers

```
schema (is the input valid?)  ->  service (is it allowed?)  ->  model (how is it stored?)
```

| Layer | Folder | Example |
|---|---|---|
| Schemas (Pydantic) | `app/schemas/` | The password has at least 8 characters |
| Services | `app/services/` | Only the owner can add members |
| Models (SQLAlchemy) | `app/models/` | Emails are unique |

Services know nothing about HTTP. The API and the LangGraph workflow can therefore use the same
functions, and tests can call them directly.

## How the code works

### Models: `app/models/`
Each class is a table and each `mapped_column` is a column. Type hints matter: `Mapped[str]`
becomes `NOT NULL`, and `Mapped[str | None]` allows NULL.

Rules are also enforced by PostgreSQL, so a bug in Python cannot save bad data:

| Rule | How |
|---|---|
| One agent per user | `UNIQUE` on `agent_profiles.user_id` |
| Weight is 1 to 5 | `CHECK` constraint |
| One budget per member per trip | Partial unique index, which covers only rows where `type = 'budget'` |
| No duplicate permanent preferences | `NULLS NOT DISTINCT`. Permanent rows have a NULL `trip_id`, and SQL normally treats two NULLs as different, so a plain `UNIQUE` would allow duplicates |
| Deleting a trip keeps memories | `ON DELETE SET NULL` |

Some rules span several tables, for example "a trip budget must belong to a group member".
A simple constraint cannot check that, so the service that saves budgets must do it.

### Migrations: `migrations/`
A migration is a numbered script that changes the database structure, like a Git commit for tables.
Alembic compared the models with the empty database and generated `0001`. Two edits were made by
hand, because Alembic does not generate them: `CREATE EXTENSION vector` and the pgvector import.
**Always read a generated migration before running it.**

### Registration: `app/services/users.py`
The user and agent profile are saved with one `commit()`. This is a **transaction**: either both
are saved or neither is.

The code does not check "does this email exist?" first. Two sign-ups at the same moment could both
see "no" (a **race condition**). It inserts the row and lets the unique constraint decide.

### Passwords: `app/core/security.py`
Argon2 is deliberately slow and adds a random **salt**, so equal passwords have different hashes.

### Groups: `app/services/groups.py`
- The creator becomes the `owner`. Only the owner can add members.
- An outsider gets "Group not found", the same as for a group that does not exist. This avoids
  revealing which groups exist.
- `joinedload` fetches members and their users in one query. Without it, 10 members would cause
  11 queries, known as the **N+1 problem**.

### Tests: `tests/conftest.py`
Tests create a temporary database, build it with the real migrations and drop it at the end.
Each test runs inside a transaction that is rolled back, so tests do not affect each other.

## Why these choices

| Choice | Why not the alternative |
|---|---|
| Alembic | `create_all()` creates missing tables but never changes existing ones. |
| Argon2 | SHA-256 is fast, which helps an attacker guess. bcrypt is also acceptable, but uses little memory, so it resists GPUs less. |
| Text + `CHECK` for enums | Native PostgreSQL enums are harder to change, especially removing a value. |
| `Numeric` for money | Floats are inexact: `0.1 + 0.2` is not exactly `0.3`. |
| Tests on PostgreSQL | SQLite has no pgvector and behaves differently for some constraints. |

## Run it

From `backend`, with the database running:

```powershell
uv sync
uv run alembic upgrade head      # create the tables
uv run pytest                    # expected: every test passes
```

Look at the tables, from the repository root:

```powershell
docker compose exec db psql -U travelsync -d travelsync -c "\dt"
docker compose exec db psql -U travelsync -d travelsync -c "\d member_preferences"
```

The first command lists 14 tables: our 13 and `alembic_version`, where Alembic stores the current
migration number.

**Try this:** in `app/services/groups.py`, remove the owner check in `add_member` and run the tests.
See which one fails, then restore the check.

## Common errors

| Error | Cause and solution |
|---|---|
| `relation "users" does not exist` | Run `uv run alembic upgrade head`. |
| `Target database is not up to date` | Upgrade before generating a new migration. |
| `type "vector" does not exist` | The extension is missing. Use the pgvector image and the migrations. |
| A new model is missing from a migration | Import it in `app/models/__init__.py`. |
| `alembic downgrade base` removed my data | It drops every table. Use it only on data you can lose. |

## Interview questions

**What is normalization, and where did you use it?**
Storing each fact once. Group membership has its own table instead of a list of names in `groups`.

**How do you model a many-to-many relationship?**
With a joining table. `group_members` links users and groups, and also stores the role.

**Why validate in both Python and the database?**
Python gives friendly messages. The database is the last protection, and the only one that
handles simultaneous requests reliably.

**What is a race condition? Give an example from your project.**
The result depends on timing. Two sign-ups with one email could both pass a Python check, but the
unique constraint lets only one succeed.

**What is a transaction?**
A group of changes that fully succeeds or fully fails. A user is never saved without an agent.

**What is the N+1 problem?**
One query for a list, then one more per row. I load the related users in the same query.

**Why is the agent profile linked to the user and not the group?**
Memory must continue across trips and groups. A link to the membership would split it.

**Why hash passwords instead of encrypting them?**
Encryption can be reversed with the key. A hash cannot be reversed, and login only needs to compare.
