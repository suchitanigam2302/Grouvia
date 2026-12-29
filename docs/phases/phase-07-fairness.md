# Phase 7: Conflict resolution and fairness

**Goal:** find the best possible compromise, never lose a good plan between rounds, and make sure the
same member does not lose out trip after trip.

## The concept

Phase 6 showed a weakness: the LLM negotiator could suggest worse plans in later rounds. We knew the
best possible score was 65.6, and the agents reached 50. Phase 7 combines both strengths:

| Good at | Used for |
|---|---|
| **LLM** | Understanding wishes, and seeing that a ferry resembles a boat cruise |
| **Python search** | Checking every combination and finding the best score |

```
propose ─> negotiate ─> review ─> close_round ──> consensus, limit, or nothing can improve: END
               ^                       │
               └── resolve_conflicts <─┘
```

## How the code works

### Conflict Resolver: `app/algorithms/conflict_resolver.py`
`find_compromises` tries every combination of activities in every possible destination. With 7
activities that is 127 per destination, about 1,000 in total, and takes well under a second.

- It skips every activity that an agent objected to.
- It returns the best plan of each destination, so members get a real choice.
- Checking everything is called **brute force** or **exhaustive search**. It always finds the best
  score, but each extra activity doubles the work. A test keeps destinations at 10 activities or fewer.

In our design document this role was partly an LLM. We made it pure Python, because the search always
finds the best-scoring plan and an LLM does not.

### Later rounds are never worse
Each round ranks the negotiator's new plans, the resolver's plans **and** all earlier plans together. A
plan drops back only when someone objects to it.

### Stopping early
The main plan is the best that a full search can find. (Until Phase 11 this was true only from round 2.) If nobody objects and there is
still no consensus, another round would repeat the same result, so the graph stops and saves LLM calls.

### When nothing suits everyone: `find_blockers`
It removes one limit at a time and checks whether options appear. The group sees, for example, "Asha's
budget" instead of only "no result". It does not say that a member *should* change it.

### Fairness: `app/algorithms/fairness.py`
**Inside one plan**, Jain's fairness index shows how equal the scores are. 1 means everyone is equally
satisfied. It is shown for information: a plan where everybody is equally unhappy also gets 1.

**Across trips**, members who scored below the group average get priority:
```
gap      = average over the last 3 finalized trips of (group average - own score)
priority = 1 + 0.3 x gap / 30, limited to 1.0 ... 1.3
```
Priority makes a member's *dissatisfaction* count more when plans are ranked. With 1.3, a score of 60
(40 points unhappy) counts as 48 (52 points unhappy). **The scores shown to users never change**, and
neither do the limits for consensus. The effect is limited, so nobody can dominate the group.

Finalized trips appear only after Phase 10 adds approvals, so today tests and the demo provide the history.

## What we measured

**The demo group** (best possible score without a boat: 65.6):

| | Group score of the best alternative |
|---|---|
| Phase 6 | 50 |
| Phase 7 | 65.6 in each of 3 runs |

**A bug found by reading the output.** Agents now review all top plans in one call. At first, Asha's agent
ignored a boat ride in the second plan. It received activity names for the first plan and only IDs for the
others. We tested a review of three plans with one boat trip each:

| | Runs that found all three boats |
|---|---|
| IDs only | 0 of 8 |
| With names and tags | 8 of 8, no false alarms |

The model could not use information it was not given. These are small samples of one scenario.

## Why these choices

| Choice | Why not the alternative |
|---|---|
| Exhaustive search | Genetic algorithms or integer programming suit much larger problems and are harder to explain. |
| LLM first, search second | Starting with the search would make the negotiator unnecessary. If the first plan is acceptable, we accept it, even if a higher score exists. This is a trade-off. |
| Average + lowest score | Ranking by the lowest score only ignores everyone else. |
| Limited priority | Unlimited priority would turn unfairness around instead of removing it. |

## Run it

From `backend`:

```powershell
uv run python -m scripts.demo_negotiation
uv run python -m scripts.demo_negotiation --lost-out Kabir
uv run pytest
```

With `--lost-out Kabir`, plans that suit Kabir can rank higher, even with a slightly lower group score.

**Try this:** set `MAX_EXTRA_PRIORITY` to `3` in `fairness.py` and run the demo with `--lost-out Kabir`.
See how one member starts to dominate, then restore it.

## Common errors

| Error | Cause and solution |
|---|---|
| The search becomes slow | A destination has too many activities. Limit them or use a heuristic. |
| Priority is always 1.0 | The group has no finalized trips yet, or the member was not below average. |
| A plan with a lower group score ranks first | Someone has priority, or the other plan has an objection. |
| Blockers are empty but there are no options | More than one limit must change. |

## Interview questions

**If the search finds the best plan, why keep the LLM negotiator?**
The search only optimises the score. The LLM understands language and memory, and its first plan is
often enough. Objections from the agents decide what the search may use. I also keep the negotiator to
show the agent collaboration, and I can say exactly what each part contributes.

**What is the complexity of your search?**
O(d x 2^n) for d destinations with n activities. With n = 7 it is tiny. For larger n I would use a greedy
or integer-programming approach.

**How do you define fairness?**
In one plan, the lowest score counts extra. Across trips, members who lost out get a limited priority.

**Why keep the selection score separate from the satisfaction score?**
Satisfaction describes how well a plan fits a member. Changing it for fairness would show users a false
number.

**How do you know your change improved the system?**
I compared it with the best possible result: 50 before, 65.6 after, on the same group.

**Tell me about a bug you found.**
My agents missed objections in the second and third plans. I measured 0 of 8 correct reviews, saw that
those plans had no activity names, and reached 8 of 8 after adding them.
