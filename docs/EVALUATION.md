# Evaluation

**Question:** is a multi-agent negotiation better than something simpler?

**Short answer:** on 8 test groups it was the only system that never planned an activity resembling a member's bad
experience. It paid for that with about 11 LLM calls instead of 1, and with lower scores than a pure search.

## Method

`backend/scripts/evaluate.py` runs three systems on 8 fixed groups of 2 to 6 members:

| System | How it works |
|---|---|
| Single prompt | One Gemini request with everybody's data and the catalogue. No agents, no checks. |
| Search only | Python tries every plan and takes the highest score. No LLM, so it cannot understand memories. |
| Agents | Our negotiation. |

Five groups include a member with a bad experience, for example a fear of heights in a group that loves adventure.
**We labelled the activities that resemble it by hand, before the first run.** The system therefore does not grade
itself. Unclear cases are not counted.

## Results

29 December 2026, `gemini-3.5-flash-lite`, one run per group.

| System | Valid plans | Unsafe plans | Accepted by all and safe | Group score | Lowest member | LLM calls |
|---|---|---|---|---|---|---|
| Single prompt | 8/8 | 4/8 | 2/8 | 66.6 | 51.1 | 1.0 |
| Search only | 8/8 | 4/8 | 4/8 | 87.7 | 83.0 | 0 |
| **Agents** | 8/8 | **0/8** | **5/8** | 77.6 | 70.0 | 10.8 |

- *Unsafe*: contains an activity we labelled as similar to a bad experience.
- *Accepted by all*: every member scores at least 50 and the group at least 65.
- *Lowest member*: the average score of the least satisfied member.

### What this shows
- **Search only wins on score, and that is expected.** It maximizes exactly the formula that measures it. But the
  formula does not know that a boat cruise is a problem for someone, so half of its plans were unsafe.
- **The agents add understanding of language.** "The boat cruise made me seasick" also rules out a ferry and a coracle.
- **Python adds the optimization.** Agents object, and the search finds the best plan without those activities.
- **The Group Negotiator's LLM adds little to the score.** The search already finds the best-scoring plan, so the
  negotiator can only match it. Removing this call would save one request per round. We keep it because it is the
  place where wishes outside the formula could be handled later, but today it is not essential.

## What the evaluation changed

A browser demo raised a question: a member asked for more nature, and her score fell from 89 to 64. We looked for
the cause.

1. **"More nature" had no effect.** She already liked nature with weight 3, and the feedback was saved with weight 3.
   Feedback now makes an existing preference stronger.
2. **Feedback could weaken a must.** The same code replaced "vegetarian, must" with "vegetarian" if someone wrote
   "tasty vegetarian food please". Feedback now never weakens a must. This was the most serious finding.
3. **Round 1 could stop at a plan that was only good enough.** The full search now runs before round 1 as well.

| Agents | Unsafe | Group score | Below the best safe plan | Rounds | LLM calls |
|---|---|---|---|---|---|
| Before | 0/8 | 77.3 | 5.6 | 1.9 | 11.0 |
| After | 0/8 | 77.6 | 5.3 | 1.8 | 10.8 |

**Change 3 helped only a little.** The difference is small enough to be chance. What the code guarantees is that a
first plan without objections has the best possible score.

**Our first explanation was mostly wrong.** Her score fell mainly because she also removed the only local food
activity in the plan. The best plan that still existed gave her 64 too.

### The remaining gap
Two groups cause almost all of the 5.3 points. A member with a knee injury from a steep trek has an agent that objects
to nearly every hike, in a group of trekkers. We labelled only the hardest treks. Whether the agent is too careful or
our labels are too narrow is a judgement, so we did not tune the prompt to improve the number.

## Limits
- 8 groups with one run each are few, and we wrote them ourselves. The single prompt had 3 unsafe plans in one run and
  4 in the next, which shows how much results move.
- Scores measure our formula, not real happiness. That needs real travellers.
- We tested one model. A stronger one could make the single prompt better.
- In each run, one agent failed once because Gemini was busy. The negotiation continued without its proposal.

## Run it again

```powershell
cd backend
uv run python -m scripts.evaluate
uv run python -m scripts.evaluate --systems Agents --runs 3
```

It takes 5 to 8 minutes, because it stays below the free limit of 15 requests per minute.
