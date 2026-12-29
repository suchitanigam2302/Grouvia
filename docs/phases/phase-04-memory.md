# Phase 4: Persistent memory

**Goal:** an agent remembers past trips and uses them when planning, and no member's agent can read
another member's private memories.

## The concept

```
Saving:  trip feedback -> reflection (LLM) -> short memories -> embeddings -> PostgreSQL
Using:   planned trip  -> search by meaning -> top 5 memories -> agent prompt
```

An **embedding** is a list of numbers (768 here) that represents meaning. Texts with similar meaning
get similar numbers. "Does she enjoy sailing?" finds "Got seasick on the boat" with no shared words.

This is **RAG** (retrieval-augmented generation): retrieve useful facts, then add them to the prompt.
The LLM itself remembers nothing between calls.

| Kind of knowledge | Stored as | Found by |
|---|---|---|
| Rules: "vegetarian", "never crowded" | Preference | Exact SQL. It is never missed. |
| Experiences: "Goa felt rushed" | Memory | Vector search. It may miss something. |

A permanent rule belongs in preferences, even if it first appears in trip feedback.

## How the code works

### Reflection: `app/agents/reflection.py`
Feedback often mixes several ideas. The LLM splits it into one sentence per idea, because one vector
for "crowded beach, great food, seasick" would describe none of them well.

### Embeddings: `app/agents/llm.py`
Stored texts and search queries get different prefixes, as the model expects. The model name is a
constant, because vectors from different models cannot be compared. Changing it means embedding every
stored memory again.

### Search: `recall` in `app/services/memories.py`
- **Cosine distance** compares the direction of two vectors. Smaller means more similar.
- Planning asks several questions at once: one per destination and one per preference. Each memory is
  ranked by its best match.
- There is **no minimum similarity**. We measured it: the related pair "prefers a relaxed pace" and
  "Goa felt too rushed" had distance 0.34, while unrelated pairs started near 0.3. Any cut-off would
  lose useful memories. The order was reliable, so we take the top 5 and the agent ignores the rest.

### Isolation: `_own_memories`
Every query for private memories starts from this one function, which filters by owner. PostgreSQL
applies the filter, so another member's memory never reaches Python or the prompt. A test gives Ravi a
query that matches Asha's memory exactly and confirms he does not get it.

A memory is private until its owner shares it. The group sees shared memories through a separate
function, and sharing can be undone.

### Making the agent use its memory
Our first version put memories in the prompt and asked the agent to use them. It then recommended a
ferry to a member who gets seasick. We measured it instead of guessing:

| Version | Runs with a bad choice |
|---|---|
| Memories in the prompt | 7 of 11 |
| Stronger wording | 7 of 11 |
| Agent lists conflicts first, Python enforces them | 0 of 12 |

In the final version the answer starts with `memory_conflicts`: the activities that resemble a bad
experience. Python rejects a proposal that includes one of them. The LLM does what it is good at
(seeing that a ferry resembles a cruise), and Python does what it is good at (never forgetting a rule).

**Limit:** these are small samples, and the agent can still leave an activity off its list. This
happened in two runs. Something that must *never* happen should be a hard preference.

## Why these choices

| Choice | Why not the alternative |
|---|---|
| Store short memories | Putting the full history in every prompt costs more and hides the useful parts. |
| pgvector | A separate vector database would need its own ownership rules and syncing. |
| Exact search, no index | One member has few memories. An approximate index (HNSW) can miss results, especially with filters. |
| Own memory code | LangGraph also offers a memory store. Our version keeps ownership rules visible and uses tables we already have. |

## Run it

From `backend`, with the database running and `GEMINI_API_KEY` set:

```powershell
uv run python -m scripts.demo_memory
uv run pytest
uv run pytest -m live      # 5 tests that call Gemini
```

The demo shows a proposal before and after feedback about a Goa trip, and shows that Ravi's agent
cannot find Asha's memory. All demo data is removed at the end.

**Try this:** remove the `.where(...)` in `_own_memories` and run `uv run pytest tests/test_memories.py`.
See which tests catch it, then restore the line.

## Common errors

| Error | Cause and solution |
|---|---|
| `expected 768 dimensions, not ...` | The model's output size and the column size differ. |
| `... status 429` | The free tier has a limit per minute. The client waits and retries; otherwise try again in a minute. |
| Search results look random | Vectors from different models are mixed, or the text covers too many ideas. |
| The agent ignores a memory | Check that it was recalled, then check `memory_conflicts`. |

## Interview questions

**What is an embedding?**
A vector that represents meaning, so similarity between texts becomes a distance between vectors.

**Why cosine distance?**
It compares direction and ignores length, which suits text embeddings.

**What is RAG, and do you use it?**
Yes. I retrieve a member's relevant memories and add them to the prompt.

**How do you guarantee memory privacy?**
Ownership is filtered inside SQL, in one shared function, and tested with a query that would match
another member's memory exactly. I do not rely on the prompt for privacy.

**Tell me about a problem you found and fixed.**
The agent recalled that a boat made the member seasick but still suggested a ferry. Stronger wording
did not help. I made it list conflicting activities first and enforced that list in Python. Bad choices
went from 7 of 11 runs to 0 of 12.

**Why does the order of fields in the output matter?**
The model writes from start to end, so earlier fields influence later ones. Listing conflicts first
makes it consider them before choosing.

**When would you add a vector index?**
When one search covers many thousands of vectors and exact search becomes measurably slow.
