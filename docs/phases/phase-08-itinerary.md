# Phase 8: Itinerary generation and validation

**Goal:** turn the chosen plan into a day-by-day timetable that respects opening hours, travel time, daily
limits and budgets, then save it and ask every member for approval. Approving comes in Phases 9 and 10.

## The concept

```
optimize_budget ─> arrange (LLM) ─> check_feasibility ──> valid: END
                       ^                    │
                       ├── problems, 1 retry┘
                       └── still problems ─> use_python_schedule ─> END
```

| Role | Uses LLM? | Job |
|---|---|---|
| Budget Optimizer | No | Repairs a plan that no longer fits |
| Itinerary Planner | Yes | Chooses the day and the *ideal* start of each activity |
| Feasibility Checker | No | Finds every problem in the timetable |

## How the code works

### The LLM wishes, Python keeps the clock: `app/algorithms/scheduling.py`
The LLM knows that a sunset fort belongs in the evening. It is less reliable with time calculations. So
it gives an ideal start, and `schedule_day` calculates the real one: not before opening, not before the
group can arrive, and early enough to finish before closing.

### Travel time
The **haversine formula** gives the straight-line distance between two coordinates. We multiply by 1.3
because roads are not straight, assume 30 km/h, and add a 10-minute buffer. **This is an estimate, not a
route.** It does not know about traffic, ferries or mountain roads.

### The checker
`find_schedule_problems` reports missing or repeated activities, wrong days, opening hours, travel gaps, too
much travel (over 180 minutes a day) and too many hours. The messages go back to the LLM for one retry.

### The Python schedule
`schedule_with_python` is a **greedy algorithm**: the least flexible activity goes first, and each one goes
where it adds the least travel and work. It has two jobs:
1. **Fallback** when the LLM fails twice. Its times are valid but less natural.
2. **Early check.** Negotiation now rejects plans that cannot be scheduled, so agents never agree on an
   impossible trip.

### Budget Optimizer: `app/algorithms/budget_optimizer.py`
Negotiated plans already fit every budget. The optimizer matters when something changes afterwards, for
example when a member lowers their budget before the group picks an alternative. It makes the fewest changes
to the plan, and between equal options keeps the most satisfying one.

### Saving: `app/services/itineraries.py`
One transaction saves the version, its items and one pending approval per member. An earlier proposal becomes
`superseded` and stays as history. `total_cost` is for the whole group.

### After the negotiation
- **Consensus:** the itinerary is created automatically and the trip becomes `awaiting_approval`.
- **No consensus:** a member picks one of the alternatives with `choose_alternative`. Everyone still has to
  approve the result.

## What we measured, and a bug the fallback was hiding

In the first demo, every itinerary was made by the Python fallback. It looked fine, but the LLM had failed each
time and nobody would have noticed. Gemini rejected our schema as too complex: it had nested lists, length limits
and a time pattern.

We made three changes: a flat list as schema, Gemini's reason in the error message, and a logged warning whenever
the planner fails.

| 12 live runs after the fix | |
|---|---|
| Valid on the first attempt | 8 |
| Valid after one correction | 4 |
| Python fallback needed | 0 |

**Lesson:** a fallback keeps the system working, but it can also hide a broken part. Always log when it is used.

## Limits

- Travel times and costs are estimates. Travel from home is not included.
- Moving between areas overnight, such as Munnar to Alleppey (about 4 hours), is not in the timetable.
- Arrival and departure times are not considered, so every day counts as a full day.

## Why these choices

| Choice | Why not the alternative |
|---|---|
| Haversine estimate | A maps API needs a key, costs money and adds a dependency. |
| Greedy fallback | Trying every order and day is slow for many activities. Greedy is fast and simple, but may miss a rare solution. |
| New version for every itinerary | Overwriting would lose history and mix up old approvals. |

## Run it

From `backend`:

```powershell
uv run python -m scripts.demo_itinerary
uv run python -m scripts.demo_itinerary --destination jaipur
uv run pytest
```

The demo prints the LLM's itinerary next to Python's own schedule. Compare when each one visits the sunset fort
in Jaipur.

**Try this:** change `open_until` of Amber Fort to `11:00` in `catalogue.json`. Run the demo and the tests, see
what happens, then restore it.

## Common errors

| Error | Cause and solution |
|---|---|
| `status 400: ... too many states for serving` | The output schema is too complex. Flatten it and move checks to Python. |
| `Itinerary planner failed` in the log | The LLM failed and Python took over. The message gives the reason. |
| `This plan no longer fits the group's limits` | Budgets or preferences changed. Pick another plan or negotiate again. |
| `There are no alternatives to choose from` | The last negotiation reached consensus, or there was none. |

## Interview questions

**Why not let the LLM write the final times?**
It makes mistakes with time calculations. In my first test, 4 of 9 drafts broke a rule, and Python found them all.

**What is a greedy algorithm?**
It takes the best choice at each step without reconsidering. It is fast but does not guarantee the best result.

**How do you calculate travel time?**
Straight-line distance with the haversine formula, a road factor and an average speed. I describe it as an estimate.

**What happens if Gemini is down?**
The itinerary falls back to a Python schedule and a warning is logged. A negotiation that has not found a plan yet
fails cleanly and can be restarted.

**Why does each itinerary have versions?**
An approval belongs to exactly what the member saw. A changed itinerary needs new approvals.

**Tell me about a hidden failure.**
My fallback worked so well that it hid a rejected API request. Comparing the output with the fallback showed they were
identical, and I added logging so it cannot happen silently again.
