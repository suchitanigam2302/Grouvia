# Phase 5: One agent per member, in parallel

**Goal:** a group of any size gets one personal agent per member, all working independently and at
the same time. The agents do not talk to each other yet (Phase 6).

## The concept

```
                 ┌─> Asha's agent  ─┐
START ── Send ───┼─> Ravi's agent  ─┼──> results ──> END
                 └─> Meera's agent ─┘
```

This pattern is called **map-reduce** or **fan-out / fan-in**: split the work, run it in parallel,
join the results.

### LangGraph in five words

| Term | Meaning here |
|---|---|
| **State** | The shared data: a list of tasks and a list of results |
| **Node** | A Python function that receives data and returns an update to the state |
| **Edge** | What runs next |
| **Send** | "Run this node with this input". The number of Sends is decided while running |
| **Reducer** | How to combine updates when several nodes write to the same field |

## How the code works

### State: `app/graph/state.py`
`results: Annotated[list[AgentResult], operator.add]` tells LangGraph to join lists. All agents write
to `results` in the same step. Without a reducer, LangGraph raises an error, because it cannot know
which write to keep.

### Graph: `app/graph/proposal_graph.py`
- `start_agents` returns one `Send` per member. No group size is written anywhere in the code.
- `personal_agent` is the same function every time. The *data* makes each agent different, which is why
  we call them logical agents.
- Expected problems, such as an impossible budget or a busy Gemini, become a `problem` in the result.
  The other agents continue. Unexpected errors are not hidden, because they are bugs.
- `collect_proposals` returns results in member order. `stream_proposals` yields each one as it
  finishes, which the progress page will use later.

### Preparing data: `app/services/negotiation.py`
All database reads happen **before** the parallel part. A SQLAlchemy session must not be shared between
threads. It also checks that every member has set a budget, and names those who have not.

### Isolation
Each `Send` carries one member's `AgentTask`. An agent cannot reveal another member's memories, because
it never receives them. A test checks every prompt for other members' data.

### Limiting parallel calls
`MAX_PARALLEL_AGENTS` (default 3) is passed to LangGraph as `max_concurrency`. More members make a run
longer, but do not send a burst of requests to Gemini. This limits calls *at the same time*, not per
minute, so the retries from Phase 3 are still needed.

In one live run, 8 agents finished in about 16 seconds with a limit of 3.

## Why these choices

| Choice | Why not the alternative |
|---|---|
| `Send` | Adding one node per member would mean building a new graph for every group size. |
| LangGraph | A `ThreadPoolExecutor` could do this phase alone. Phase 6 needs loops, routing and shared state, and LangGraph gives all of them in one model. |
| Threads | LLM calls mostly wait for the network, and Python threads can wait at the same time. Separate processes would help only with heavy calculation. |
| Problems as data | An exception in one node would cancel the whole graph run. |

## Run it

From `backend`:

```powershell
uv sync
uv run python -m scripts.demo_group
uv run python -m scripts.demo_group --members 8
uv run pytest
```

Agents print as they finish, so the order changes. Diya's budget of ₹1,000 is impossible on purpose:
her agent reports a problem and the others still succeed.

**Try this:** set `MAX_PARALLEL_AGENTS=1` in `.env`, run the demo again and compare the total time.

## Common errors

| Error | Cause and solution |
|---|---|
| `InvalidUpdateError: Can receive only one value per step` | Parallel nodes wrote to a field that has no reducer. |
| `Gemini request failed with status 429` for some members | The per-minute limit was reached. Lower `MAX_PARALLEL_AGENTS` or wait a minute. |
| `These members still need to set a budget` | Every member needs a budget for the trip. |
| Session errors inside a node | Do not use the database session in parallel nodes. |

## Interview questions

**How do you support any number of agents?**
I return one `Send` per member at run time. The graph has one agent node, and tests run it with
0, 1, 3 and 12 members.

**Are these really separate agents if they share one function?**
Yes, logically. Each run has its own data, goal and LLM conversation. Sharing code avoids repetition.

**What is a reducer?**
A function that combines several updates to one state field. Mine joins lists.

**What happens if one agent fails?**
Its result contains a problem message and the rest continue. The group can then see who is affected.

**Python has the GIL. Do threads help?**
Yes, for waiting on the network, because the GIL is released while waiting. They would not speed up
heavy calculation in Python.

**How do you keep members' data separate?**
By giving each agent only its own data. This is stronger than asking the LLM to keep a secret.

**Why not start every agent at once?**
It is fastest for small groups, but a large group would hit the API rate limit.
