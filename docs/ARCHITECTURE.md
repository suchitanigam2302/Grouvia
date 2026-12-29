# TravelSync AI: Architecture

This is the design for the whole project. Sections describe the planned system; the
[roadmap](#7-development-roadmap) shows what is actually built.

## 1. System architecture

```mermaid
flowchart TD
    UI["React + Vite frontend"] -->|"HTTP / JSON"| API["FastAPI routes"]
    API --> SVC["Services: users, groups, trips, approvals"]
    API -->|"starts a background run"| GRAPH["LangGraph negotiation workflow"]
    GRAPH --> LLM["Gemini API: understand and propose"]
    GRAPH --> ALGO["Python algorithms: score, validate, compare"]
    GRAPH --> MEM["Memory service"]
    GRAPH --> CAT["Destination catalogue (JSON)"]
    SVC --> DB[("PostgreSQL + pgvector")]
    MEM --> DB
    GRAPH -->|"saves proposals, rounds, itineraries"| DB
```

The central rule: **the LLM proposes, Python decides.** Gemini reads natural language and
suggests ideas. Python calculates every score, checks every budget and decides when to stop.

### Key design decisions

| Decision | Reason |
|---|---|
| One backend application, not microservices | One developer, one database. Splitting adds network failures and deployment work with no benefit. |
| Synchronous Python code | Easier to read and debug. FastAPI runs normal `def` routes in a thread pool, which is enough at this size. |
| Negotiation runs as a FastAPI background task | It can take minutes, too long for one HTTP request. The run saves progress to PostgreSQL and the frontend polls for it. No Redis is needed. Limitation: a run is lost if the server restarts, so it must be marked failed and restarted. |
| Approval state lives in PostgreSQL, not in a paused graph | Members may take days to respond. A change request starts a new graph run with the feedback as input. |
| Activities come from a small catalogue file | The LLM selects items by ID, so it cannot invent places or prices. Costs are estimates, not live prices. |

## 2. Agents

"Agent" here means a role in the workflow with its own input, output and responsibility.
Not every role needs an LLM.

| Role | Uses LLM? | Input | Responsibility and output |
|---|---|---|---|
| **Personal Travel Agent** (one per member) | Yes | That member's preferences, own memories, trip details | Represents one person. Proposes destinations and activities, reviews others' proposals, and says what it can give up. |
| **Preference Analyzer** | Yes, for free text | Raw preference text | Converts text such as "I can't stand crowds" into structured preferences with a category, weight and hard/flexible flag. |
| **Group Negotiator** | Yes, to combine proposals | All proposals and conflicts | Runs each round and builds a candidate plan. Python routing decides whether to continue. |
| **Conflict Resolver** | No | Options, members, objections | Detects opposite wishes, and searches every valid plan for the best compromises. |
| **Fairness Evaluator** | No | Candidate plan, preferences, past scores | Calculates individual satisfaction, group satisfaction and fairness. |
| **Itinerary Planner** | Yes | Agreed activities | Chooses the day and ideal start of each activity. Python calculates the real times. |
| **Budget Optimizer** | No | Chosen plan, current budgets | Repairs a plan that no longer fits, with as few changes as possible. |
| **Feasibility Checker** | No | Itinerary | Checks time overlaps, travel time, day length and hard constraints. |

The four "No" roles are deterministic graph nodes. In an interview, say so directly:
arithmetic belongs in code because it must be correct, repeatable and testable.

### Why personal agents are "logical"

There is one Personal Agent *function*. For every member, LangGraph's `Send` starts a separate
run of it with only that member's data. Three members give three parallel runs; eight members
give eight. No member count is hardcoded, and one agent never receives another's private memories.

## 3. Negotiation workflow

```mermaid
flowchart TD
    A["Load trip and members"] --> B["Preference Analyzer"]
    B --> S["Conflict Resolver searches every plan"]
    S -->|"one Send per member"| C["Personal Agents propose in parallel"]
    C --> E["Group Negotiator suggests plans"]
    D["Conflict Resolver searches again without the objections"] --> E
    E --> F["Fairness Evaluator scores plan"]
    F -->|"one Send per member"| R["Personal Agents review the plan"]
    R -->|"no consensus, rounds left"| D
    R -->|"consensus"| I["Budget Optimizer"]
    G["Itinerary Planner"]
    R -->|"no rounds left, or no better plan exists"| H["Pick best feasible alternatives"]
    I --> G
    G --> J["Feasibility Checker"]
    J -->|"problems, retry left"| G
    J -->|"valid"| K["Save version, ask for approval"]
    J -->|"no retry left"| P["Python schedule"]
    P --> K
    H -->|"a member picks one"| I
    K -->|"change requested: new run"| A
    K -->|"everyone approved"| L["Finalized"]
```

Both loops have a configurable limit, so the graph always ends.

### Scoring (starting values, tuned in Phase 7)

**Activity match.** The weighted average over the member's activity preferences. A liked type scores
0.7 when the plan has one such activity and 1 when it has two or more. A disliked type scores 1 minus
its share of the plan. We score whole plans, not single activities: one beach day can satisfy a beach
lover even when the other activities are something else.

**Parts without preferences are left out**, and the remaining weights are scaled up.

**Individual satisfaction (0-100):**

```
satisfaction(m) = 100 x (0.50 x activity_match
                       + 0.20 x destination_match
                       + 0.15 x budget_comfort
                       + 0.10 x food_match
                       + 0.05 x pace_match)
```

**Group satisfaction:**

```
group = 0.6 x average(satisfaction) + 0.4 x minimum(satisfaction)
```

An average alone hides an unhappy member: scores of 95, 95 and 20 average 70, but the
formula gives 50.

**Hard constraints are never scored.** Breaking one rejects the plan. Otherwise a high score
elsewhere could "pay for" serving peanuts to someone with an allergy.

**Consensus** needs all of these: no hard constraint broken, every member at 50 or more, group
satisfaction at 65 or more, and no activity that an agent objected to because of a bad memory.

**Fairness across trips.** A member who scored below the group average on the last 3 finalized trips
gets a priority between 1.0 and 1.3. Their dissatisfaction then counts more when plans are ranked. It
affects ranking only; reported satisfaction scores and the consensus limits stay unmodified.

## 4. Memory

| Type | Example | Stored in |
|---|---|---|
| Permanent preference | "Vegetarian" | `member_preferences`, `trip_id` is NULL |
| Trip-specific preference | "Want beaches this time" | `member_preferences`, `trip_id` is set |
| Semantic memory | "Found the Goa trip too rushed" | `agent_memories`, with an embedding |

Facts that must always apply are read with normal SQL. Only experiences use vector search,
because similarity search can miss a row, and an allergy must never be missed.

**Isolation.** Every memory query must filter by the owner's agent profile. The memory service
requires that ID, and tests will confirm that one member cannot retrieve another's memories.

## 5. Database design

```mermaid
erDiagram
    users ||--|| agent_profiles : "has one"
    users ||--o{ group_members : joins
    groups ||--o{ group_members : contains
    users ||--o{ member_preferences : sets
    agent_profiles ||--o{ agent_memories : remembers
    groups ||--o{ trips : plans
    trips ||--o{ member_preferences : "may scope"
    trips ||--o{ trip_constraints : has
    trips ||--o{ negotiation_rounds : has
    negotiation_rounds ||--o{ agent_proposals : contains
    agent_profiles ||--o{ agent_proposals : makes
    trips ||--o{ itinerary_versions : has
    itinerary_versions ||--o{ itinerary_items : contains
    itinerary_versions ||--o{ itinerary_approvals : needs
    users ||--o{ itinerary_approvals : gives
```

| Table | Important columns | Notes |
|---|---|---|
| `users` | id, name, email, password_hash | Email is unique. Passwords are hashed. |
| `groups` | id, name, created_by | |
| `group_members` | group_id, user_id, role | Unique (group_id, user_id). Links many users to many groups. |
| `agent_profiles` | id, user_id, travel_style, summary | `user_id` is unique. |
| `member_preferences` | user_id, trip_id (nullable), category, value, sentiment, weight, is_hard | NULL trip = permanent. Weight is checked to be 1-5. |
| `agent_memories` | agent_profile_id, source_trip_id, content, embedding, is_shared | `is_shared` defaults to false. |
| `trips` | group_id, title, start_date, end_date, group_budget, status | End date cannot be before start date. |
| `trip_constraints` | trip_id, user_id (nullable), type, numeric_value, text_value | NULL user = whole group. Individual trip budgets live here. |
| `negotiation_rounds` | trip_id, run_number, round_number, status, conflicts, plans, blockers, problem, group_score | Unique (trip, run, round). `plans` is ranked, best first. |
| `agent_proposals` | round_id, agent_profile_id, content | One proposal per agent per round. |
| `itinerary_versions` | trip_id, version_number, status, group_score, total_cost | A change creates a new version; old ones are kept. |
| `itinerary_items` | version_id, day_number, start_time, end_time, activity_id, estimated_cost | `activity_id` refers to the catalogue. |
| `itinerary_approvals` | version_id, user_id, status, feedback, rejected_activities, satisfaction_score | Unique (version, user). |

### Decisions worth explaining

- **The agent profile belongs to the user, not to the group membership.** Otherwise the agent
  would forget everything when its member joined another group.
- **JSONB only for proposals, plans and conflicts.** They are read as whole documents and their shape
  may change. Data that is filtered, joined or validated has real columns.
- **A new itinerary version needs new approvals.** An approval given to version 1 cannot count
  for version 2, because it points to the version, not the trip.
- **No vector index at first.** Each search covers one member's memories, perhaps a few hundred
  rows. An exact scan is fast and always correct; an approximate index can miss results.

## 6. Technology choices

| Technology | Why it was selected | Why not the alternatives |
|---|---|---|
| **LangGraph** | Explicit state, loops, conditional routes and dynamic parallel runs, which match negotiation rounds. | CrewAI and AutoGen hide more of the control flow. A plain LangChain chain is not designed for loops. Plain Python would work, but we would write state merging and parallel runs ourselves. |
| **Gemini API** | Has a free tier, structured JSON output and embeddings from one provider. | Other hosted LLMs would also work. Local models need strong hardware. LLM calls stay in one module so the provider can be changed. |
| **FastAPI** | Validates input with Pydantic, the same library we use for agent output. Creates API docs automatically. | Flask needs extra libraries for validation. Django includes much we would not use. |
| **PostgreSQL** | The data is strongly related and needs foreign keys and transactions. | MongoDB makes these relationships harder to enforce. SQLite has no pgvector. |
| **pgvector** | Memories and users stay in one database, so ownership filters are ordinary SQL. | Pinecone or Chroma would add a second data store to keep in sync. |
| **SQLAlchemy + Alembic** | Python models plus versioned schema changes. | Raw SQL needs more repeated code. `create_all()` cannot change existing tables. |
| **React + Vite** | Component-based UI with a fast development server. | Next.js adds server rendering that a logged-in app does not need. |
| **uv** | Fast installs, and a lockfile that gives everyone the same versions. | `pip` with `requirements.txt` works but does not lock indirect dependencies by default. |
| **Docker Compose** | Runs PostgreSQL with pgvector already installed. | Installing pgvector on Windows by hand requires compiling it. |

## 7. Development roadmap

| Phase | Deliverable | Status |
|---|---|---|
| 1 | Architecture, project setup, database container, health checks | Done |
| 2 | Tables, migrations, user and group services | Done |
| 3 | Preference collection, destination catalogue, one Personal Travel Agent with structured output | Done |
| 4 | Persistent memory with pgvector and isolation tests | Done |
| 5 | Parallel personal agents for any number of members | Done |
| 6 | LangGraph negotiation loop, individual and group scores | Done |
| 7 | Conflict resolution, fairness across trips, better alternatives | Done |
| 8 | Itinerary generation, budget optimizing, feasibility checks | Done |
| 9 | FastAPI endpoints, login, background negotiation, approvals | Done |
| 10 | React frontend | Done |
| 11 | Browser tests, evaluation, CI, production image | Done |

## 8. Folder structure

Folders are created in the phase that first needs them.

```
Grouvia/
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI entry point             (Phase 1)
│   │   ├── web.py           # API and React app together      (Phase 11)
│   │   ├── core/            # settings, security              (Phase 1)
│   │   ├── api/             # HTTP routes                     (Phase 1, 9)
│   │   ├── db/              # engine and sessions             (Phase 1)
│   │   ├── models/          # SQLAlchemy tables               (Phase 2)
│   │   ├── schemas/         # Pydantic input/output shapes    (Phase 2)
│   │   ├── services/        # business logic, memory          (Phase 2, 4)
│   │   ├── catalogue.py     # loads the destination catalogue (Phase 3)
│   │   ├── agents/          # LLM roles, prompts, client      (Phase 3)
│   │   ├── data/            # destination catalogue           (Phase 3)
│   │   ├── graph/           # LangGraph state, nodes, routes  (Phase 5, 6)
│   │   └── algorithms/      # rules, scoring, fairness        (Phase 3, 7, 8)
│   ├── migrations/          # Alembic                         (Phase 2)
│   ├── scripts/             # command-line demos              (Phase 3)
│   ├── tests/
│   ├── pyproject.toml
│   └── uv.lock
├── frontend/                # React + Vite                    (Phase 10)
│   ├── src/
│   │   ├── api/             # the only code that calls the API
│   │   ├── context/         # logged-in user, catalogue names
│   │   ├── hooks/           # loading, actions, polling
│   │   ├── components/      # parts used by several pages
│   │   ├── lib/             # formatting
│   │   ├── pages/           # one file per page
│   │   └── test/            # page tests with a fake API
│   └── e2e/                 # browser tests                   (Phase 11)
├── docs/
│   ├── ARCHITECTURE.md
│   ├── EVALUATION.md
│   └── phases/              # learning notes for each phase
├── .github/workflows/ci.yml # checks for every push            (Phase 11)
├── Dockerfile               # API and frontend in one image    (Phase 11)
├── docker-compose.yml
├── .env.example
└── README.md
```

`algorithms/` never imports an LLM or the database. Its functions take data and return data,
so the most important logic can be tested quickly without an API key.
