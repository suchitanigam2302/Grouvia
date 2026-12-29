# Phase 6: Negotiation

**Goal:** the agents negotiate one plan for the whole group over a limited number of rounds, and every
round is saved. Fairness across trips and smarter conflict resolution come in Phase 7.

## The concept

```
find_options ─> propose (one per member) ─> negotiate ─> review (one per member) ─> close_round
     │                                          ^                                        │
     └─ nothing possible: END                   └──── no consensus and rounds left ──────┤
                                                                                         └─> END
```

| Step | Who | What happens |
|---|---|---|
| `find_options` | Python | Keeps only what breaks nobody's hard constraints, and lists conflicts |
| `propose` | Personal agents | Each suggests trips for its own member (Phase 5) |
| `negotiate` | Group Negotiator (LLM) | Suggests up to 3 group plans. Python checks, scores and ranks them |
| `review` | Personal agents | Each objects, requests activities or gives something up |
| `close_round` | Python | Decides whether there is consensus |

## How the code works

### Scores: `app/algorithms/satisfaction.py`
```
satisfaction = 100 x weighted average of:
  activities 0.50, destination 0.20, budget 0.15, food 0.10, pace 0.05
group score  = 0.6 x average + 0.4 x lowest member
```
- A liked activity type scores 0.7 when the plan has one such activity and 1 when it has two or more.
  A disliked type loses score by its share of the plan.
- A part the member said nothing about is left out, and the other weights are scaled up.
- These weights are design choices, not scientific values. They are constants, so they are easy to tune.

### Consensus
Python declares consensus only if **all** of these are true:
1. Every member scores at least 50, and the group score is at least 65.
2. No activity in the plan has ever been objected to.
3. Every review succeeded. A failed review might hide an objection.

### Objections
The score already covers preferences, so an agent may object only because of a bad **memory**, which the
score cannot see. Python accepts an objection only if the activity is in the plan and the quoted memory
really exists.

### Privacy: what agents may share
An agent's reason might say "avoids boats after getting seasick", which reveals a private memory.
Shared messages therefore contain only IDs and flags. The group sees *that* an agent objects to the
cruise, not why. (Others may still guess. The objection itself has to be visible for negotiation.)
A test puts a memory into every free-text field and confirms that it never gets out.

### The loop always ends
`_continue_or_stop` ends on consensus or after `MAX_NEGOTIATION_ROUNDS` (default 3). LangGraph's
`recursion_limit` is a second safety stop. Without agreement, members get the best different plans,
starting with those nobody objected to.

### Saving: `run_negotiation` in `app/services/negotiation.py`
- The graph streams its steps, and each round is saved when it ends, so a progress page can show it.
- A trip is claimed with one `UPDATE ... WHERE status is not negotiating`. If two members press Start
  together, only one succeeds.
- On an error, the round and trip are marked `failed` and can be retried. If the *server* stops in the
  middle, the trip stays in `negotiating`. Phase 9 will handle that at startup.
- Migration `0002` adds the `plans` column.

## What a real run showed

The demo group is difficult on purpose: Ravi dislikes crowds, and Kabir likes crowds and nightlife.
In one live run:

- Asha's agent objected to a boat cruise because of a private memory, and it was replaced.
- No consensus was reached after 3 rounds, and the group score *fell* from 63 to 48.

To judge the result, we scored every possible plan for this group (904 valid ones):

| | Group score |
|---|---|
| Best possible plan without a boat | 65.6 |
| Best alternative from the agents without an objection | 50 |

No plan could reach consensus, because the best one leaves Ravi at 49. "No agreement" was therefore
**correct**, but the alternatives were weaker than they could be. Phase 7 works on this gap.

## Why these choices

| Choice | Why not the alternative |
|---|---|
| A central negotiator | If every agent messaged every other agent, 8 agents would need 56 messages a round. |
| Python decides consensus | An LLM may agree just to be polite, and cannot be tested reliably. |
| Several plans per round | One LLM call gives Python more plans to choose from. |
| Average plus lowest score | An average alone hides an unhappy member. The lowest alone ignores everyone else. |

## Run it

From `backend`:

```powershell
uv run alembic upgrade head
uv run python -m scripts.demo_negotiation
uv run pytest
```

The demo makes up to 19 Gemini calls, plus any corrections, and saves nothing. Results differ between runs.

**Try this:** change Ravi's dislike of crowds to `weight 1` in the demo and see whether the group agrees.

## Common errors

| Error | Cause and solution |
|---|---|
| `column negotiation_rounds.plans does not exist` | Run `uv run alembic upgrade head`. |
| `This trip is already being negotiated or is finalized` | Another run is active, or the plan is final. |
| `GraphRecursionError` | A route never reaches `END`. Check the routing functions. |
| `Gemini request failed with status 429` | Too many calls per minute. Use fewer rounds or wait. |

## Interview questions

**How do your agents negotiate?**
Personal agents propose, a neutral negotiator combines the proposals, and personal agents review the
result. Structured objections, requests and concessions go into the next round.

**How do you know the negotiation ends?**
The number of rounds is limited in code, with LangGraph's recursion limit as a second stop.

**Who decides that there is consensus?**
Python, using fixed score limits and objections. The LLM only suggests.

**Could an agent leak private data to the group?**
Only checked IDs and flags are shared. Free text never leaves the personal agent.

**The number of plans is small. Why use an LLM at all?**
For scoring alone, Python could test every plan, and I used that to measure my agents. The LLM is needed
to understand free text and connect memories to activities, such as a ferry and seasickness. Phase 7
combines both.

**What was the weakness of your first version?**
Later rounds could get worse. I found it by comparing the result with the best possible plan.
