"""Watch four personal agents negotiate one trip with the real Gemini API. Nothing is saved.

From the backend folder:
    uv run python -m scripts.demo_negotiation
    uv run python -m scripts.demo_negotiation --lost-out Kabir
"""

import argparse
import sys
from datetime import date

from app.agents.llm import LLMError, get_llm
from app.catalogue import get_catalogue
from app.core.config import get_settings
from app.graph.negotiation_graph import best_plans, stream_negotiation
from app.graph.state import AgentTask
from app.schemas.preference import PreferenceInput
from app.schemas.trip import MemberContext

# Preferences: (category, value, sentiment, weight, hard)
MEMBERS = {
    "Asha": (
        18000,
        [("activity", "beach", "like", 5, False), ("activity", "relaxation", "like", 3, False)],
        ["The boat cruise in Goa made me seasick."],
    ),
    "Ravi": (
        16000,
        [("activity", "trekking", "like", 5, False), ("activity", "crowded", "dislike", 4, False)],
        [],
    ),
    "Meera": (
        20000,
        [("activity", "heritage", "like", 4, False), ("food", "vegetarian", "like", 5, True)],
        [],
    ),
    "Kabir": (
        25000,
        [("activity", "nightlife", "like", 3, False), ("activity", "crowded", "like", 2, False)],
        [],
    ),
}


def make_tasks() -> list[AgentTask]:
    fields = ("category", "value", "sentiment", "weight", "is_hard")
    return [
        AgentTask(
            user_id=i,
            context=MemberContext(
                start_date=date(2027, 1, 10),
                end_date=date(2027, 1, 13),
                budget=budget,
                preferences=[
                    PreferenceInput(**dict(zip(fields, p, strict=True))) for p in preferences
                ],
                memories=memories,
            ),
        )
        for i, (budget, preferences, memories) in enumerate(MEMBERS.values())
    ]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--lost-out", choices=MEMBERS, help="was unhappy on past trips")
    lost_out = parser.parse_args().lost_out
    settings, catalogue = get_settings(), get_catalogue()
    names = list(MEMBERS)
    places = {d.id: d.name for d in catalogue.destinations}
    activities = {a.id: a.name for d in catalogue.destinations for a in d.activities}
    tasks = make_tasks()

    def show(plan) -> None:
        print(f"  {places[plan.destination_id]}, ₹{plan.cost_per_person:,} per person")
        print(f"    {', '.join(activities[i] for i in plan.activity_ids)}")
        scores = ", ".join(f"{names[s.user_id]} {s.satisfaction:.0f}" for s in plan.member_scores)
        print(f"    Group score {plan.group_score:.0f}, fairness {plan.fairness:.2f} ({scores})")

    if lost_out:
        print(f"{lost_out} lost out on past trips and gets priority 1.3")
    rounds = []
    for step, changes in stream_negotiation(
        get_llm(),
        catalogue,
        tasks,
        None,
        {names.index(lost_out): 1.3} if lost_out else {},
        settings.max_negotiation_rounds,
        settings.max_parallel_agents,
    ):
        if step == "find_options":
            print("Possible for everyone:", ", ".join(places[d.id] for d in changes["options"]))
            for c in changes["conflicts"]:
                wanted = ", ".join(names[i] for i in c.wanted_by)
                unwanted = ", ".join(names[i] for i in c.unwanted_by)
                print(f"Conflict over {c.value}: {wanted} for, {unwanted} against")
            print()
        elif step == "propose":
            for p in changes["proposals"]:
                wishes = ", ".join(places[c.destination_id] for c in p.choices) or p.problem
                print(f"{names[p.user_id]}'s agent proposes: {wishes}")
        elif step == "negotiate":
            print(f"\nRound {changes['round_number']}: the negotiator suggests")
            for plan in changes["plans"][:1]:
                show(plan)
            others = [f"{places[p.destination_id]} ({p.group_score:.0f})" for p in changes["plans"]]
            print(f"  Also considered: {', '.join(others[1:]) or 'nothing else'}")
        elif step == "review":
            for r in changes["reviews"]:
                parts = [
                    f"{label} {', '.join(activities[i] for i in ids)}"
                    for label, ids in (
                        ("objects to", r.objections),
                        ("asks for", r.requests),
                        ("gives up", r.gives_up),
                    )
                    if ids
                ]
                print(f"  {names[r.user_id]}'s agent: {r.problem or '; '.join(parts) or 'agrees'}")
        elif step == "resolve_conflicts":
            top = changes["suggestions"][:1]
            print("\nConflict resolver: checked every plan. Best possible group score:", end=" ")
            print(f"{top[0].group_score:.0f}" if top else "none")
        elif step == "close_round":
            rounds += changes["rounds"]
            print("  Consensus!" if rounds[-1].consensus else "  No consensus")

    plans = best_plans(rounds)
    agreed = rounds and rounds[-1].consensus
    print("\nAgreed plan:" if agreed else "\nNo agreement. Best alternatives:")
    for plan in plans:
        show(plan)
        print(f"    {plan.compromise}")


if __name__ == "__main__":
    try:
        main()
    except LLMError as exc:
        sys.exit(f"Demo stopped: {exc}")
