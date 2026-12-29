# Phase 3: One Personal Travel Agent

**Goal:** one agent reads a member's own words and proposes trips that respect their budget and
hard constraints. It has no memory yet (Phase 4) and does not negotiate (Phase 6).

## The concept

```
"I love trekking, strictly vegetarian"
   -> Preference Analyzer (LLM)      structured preferences
   -> allowed_destinations (Python)  removes options that break hard rules
   -> Personal Agent (LLM)           picks and explains up to 3 choices
   -> find_problems (Python)         checks IDs, budget, hours and required activities
   -> valid: add prices   |   invalid: send the problems back, one more try
```

**What makes this an agent and not just a prompt?** It has a goal (represent one member), works
within rules, gets feedback on its answer and corrects itself. It is a small agent: the steps are
fixed, and the loop is limited to two attempts.

## How the code works

### Catalogue: `app/data/catalogue.json` and `app/catalogue.py`
The file holds 8 Indian destinations with 7 activities each. The LLM returns IDs from it, and Python
rejects any other ID, so an invented place cannot reach the user.

Prices are **approximate estimates in ₹ per person, not live prices**. Stay assumes a shared room, and
travel from home is not included.

### Preferences: `app/schemas/preference.py`
Values come from fixed lists, for example `trekking` or `crowded`. Python can compare fixed values;
it cannot reliably compare "I like hiking" with "trek".

| Field | Meaning |
|---|---|
| `weight` 1-5 | How important it is. It can be traded in a negotiation. |
| `is_hard` | Must never be broken. It cannot be traded. |

### Permanent and trip-specific: `app/services/preferences.py`
A trip-specific preference replaces the permanent one for that trip only. Saving the same preference
twice updates it with PostgreSQL's `INSERT ... ON CONFLICT DO UPDATE`, called an **upsert**.

### Preference Analyzer: `app/agents/preference_analyzer.py`
It returns *drafts*. The member should confirm them before they are saved, because the LLM could
misread a hard constraint. The confirmation screen is part of Phase 10.

### Rules: `app/algorithms/proposal_rules.py`
```
cost = stay_per_night x (days - 1) + food_per_day x days + activity costs
```
Activity hours are limited by pace: 5 a day for relaxed, 7 for moderate and 9 for packed.

Hard rules run twice. Filtering **before** the LLM means it never sees a forbidden option. Checking
**after** catches mistakes such as going over budget.

### What Python cannot verify
The catalogue has no allergy data. A hard constraint such as "peanut allergy" is returned in
`unverified_constraints` so a person checks it. The system must not suggest that it is safe.

### Gemini client: `app/agents/llm.py`
- `response_schema` makes Gemini answer in JSON of our shape. Pydantic checks it again.
- Errors 429 and 503 are retried with growing waits, called **exponential backoff**.
- Agents depend on the `StructuredLLM` protocol, not on Gemini. Tests pass in a fake, so they are
  fast, free and repeatable.

### Privacy
The prompt does not include the member's name or email. Their message and preferences are sent to
Google. On the free tier, Google may use that content to improve its products, so use fictional data
for demos.

## Why these choices

| Choice | Why not the alternative |
|---|---|
| Catalogue in a JSON file | Asking the LLM for places risks invented ones. A live travel API adds keys, cost and limits. |
| Structured output | Reading free text with regular expressions breaks when the wording changes. |
| Direct Gemini SDK | LangChain's wrapper adds a layer that one call does not need. LangGraph works with any Python function. |
| `gemini-3.5-flash-lite` | It answered reliably in our tests, while larger Flash models returned "high demand" errors. Change `GEMINI_MODEL` in `.env` to try others. |

## Run it

Set `GEMINI_API_KEY` in `.env`. Then, from `backend`:

```powershell
uv sync
uv run python -m scripts.demo_personal_agent
uv run python -m scripts.demo_personal_agent --budget 7000 --text "I love forts and street food"

uv run pytest             # does not call Gemini
uv run pytest -m live     # 2 tests that call the real Gemini API
```

The demo prints the preferences found, then up to three priced choices with reasons. The wording
changes between runs; the budget and hard rules always hold.

**Try this:** run the demo with `--budget 1000`. Python stops before the proposal step, because no
destination is affordable.

## Common errors

| Error | Cause and solution |
|---|---|
| `Set GEMINI_API_KEY in .env` | The key is missing. |
| `Gemini request failed with status 400` or `403` | The key is wrong or restricted. |
| `... status 404` | The model name is wrong or not available to your key. |
| `... status 429` | The quota is used up. Wait, or use another model. |
| `... status 503` | The model is busy, even after retries. Try later or change `GEMINI_MODEL`. |
| `No destination fits the hard constraints and budget` | This is a correct result. Raise the budget or relax a rule. |

## Interview questions

**How do you prevent hallucinations?**
The LLM chooses from a catalogue by ID, and Python rejects unknown IDs. Its written reasons could
still be inaccurate, so they are only shown as explanations and never used for decisions.

**Why not let the LLM check the budget?**
LLMs can make arithmetic mistakes and may answer differently each time. Python is exact and testable.

**What is structured output?**
The model must answer in a given JSON shape. It guarantees structure, not correctness, so I still
validate the content.

**How do you test code that uses an LLM?**
Unit tests use a fake with prepared answers. A few live tests check properties, such as "within
budget", instead of exact wording.

**What is prompt injection, and how do you limit it?**
User text that tries to act as an instruction. The prompt marks it as data, but that is not a
guarantee. The real protection is that Python validates the output and the agent has no tools that
could cause harm.

**What is the difference between hard and soft constraints?**
A soft preference can be traded for something better. A hard constraint removes the option.

**Why use exponential backoff?**
Retrying immediately adds load to a busy service. Growing waits give it time to recover.
