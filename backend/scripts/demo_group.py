"""Run one personal agent per member in parallel, with the real Gemini API. Nothing is saved.

From the backend folder:
    uv run python -m scripts.demo_group
    uv run python -m scripts.demo_group --members 8
"""

import argparse
import sys
import time
from datetime import date

from app.agents.llm import LLMError, get_llm
from app.catalogue import get_catalogue
from app.core.config import get_settings
from app.graph.proposal_graph import stream_proposals
from app.graph.state import AgentTask
from app.schemas.preference import PreferenceInput
from app.schemas.trip import MemberContext

# Name, budget in rupees, and preferences: (category, value, sentiment, weight, hard)
MEMBERS = [
    ("Asha", 20000, [("activity", "beach", "like", 5, False)]),
    ("Ravi", 15000, [("activity", "trekking", "like", 5, False)]),
    (
        "Meera",
        18000,
        [("activity", "heritage", "like", 4, False), ("food", "jain", "like", 5, True)],
    ),
    ("Kabir", 25000, [("activity", "adventure", "like", 5, False)]),
    ("Diya", 1000, [("activity", "shopping", "like", 3, False)]),
    ("Arjun", 16000, [("activity", "wildlife", "like", 4, False)]),
    ("Sara", 22000, [("activity", "relaxation", "like", 5, False)]),
    ("Dev", 14000, [("activity", "local_food", "like", 5, False)]),
]


def make_task(user_id: int, budget: int, preferences: list[tuple]) -> AgentTask:
    fields = ("category", "value", "sentiment", "weight", "is_hard")
    return AgentTask(
        user_id=user_id,
        context=MemberContext(
            start_date=date(2027, 1, 10),
            end_date=date(2027, 1, 13),
            budget=budget,
            preferences=[PreferenceInput(**dict(zip(fields, p, strict=True))) for p in preferences],
        ),
    )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--members", type=int, default=5, choices=range(1, len(MEMBERS) + 1))
    chosen = MEMBERS[: parser.parse_args().members]

    limit = get_settings().max_parallel_agents
    catalogue = get_catalogue()
    names = {d.id: d.name for d in catalogue.destinations}
    tasks = [make_task(i, budget, prefs) for i, (_, budget, prefs) in enumerate(chosen)]

    print(f"Starting {len(tasks)} agents, at most {limit} at a time\n")
    start = time.perf_counter()
    for result in stream_proposals(get_llm(), catalogue, tasks, limit):
        print(f"[{time.perf_counter() - start:4.1f}s] {chosen[result.user_id][0]}'s agent:")
        if result.proposal is None:
            print(f"    Problem: {result.problem}")
            continue
        for rank, choice in enumerate(result.proposal.choices, start=1):
            place = names[choice.destination_id]
            print(f"    {rank}. {place}, about ₹{choice.estimated_cost:,}: {choice.reason}")


if __name__ == "__main__":
    try:
        main()
    except LLMError as exc:
        sys.exit(f"Demo stopped: {exc}")
