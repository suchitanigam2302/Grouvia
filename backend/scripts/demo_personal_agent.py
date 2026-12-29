"""Try one Personal Travel Agent with the real Gemini API. Nothing is saved.

From the backend folder:
    uv run python -m scripts.demo_personal_agent
    uv run python -m scripts.demo_personal_agent --budget 9000 --text "I love forts"
"""

import argparse
import sys
from datetime import date, timedelta
from decimal import Decimal

from app.agents.llm import LLMError, get_llm
from app.agents.personal_agent import InvalidProposalError, NoFeasibleOptionError, propose_trip
from app.agents.preference_analyzer import analyze_preferences
from app.catalogue import get_catalogue
from app.schemas.trip import MemberContext

SAMPLE_TEXT = (
    "I love trekking and quiet places in nature. I am strictly vegetarian and allergic to "
    "peanuts. I don't really enjoy crowded places. Please keep the trip relaxed."
)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # lets the Windows console print the rupee sign
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", default=SAMPLE_TEXT)
    parser.add_argument("--budget", type=Decimal, default=Decimal(15000))
    parser.add_argument("--days", type=int, default=4)
    args = parser.parse_args()

    llm, catalogue = get_llm(), get_catalogue()
    print(f"Member says: {args.text}\n\nPreferences found:")
    preferences = analyze_preferences(llm, args.text)
    for p in preferences:
        kind = "HARD" if p.is_hard else f"weight {p.weight}"
        print(f"  {p.sentiment:8} {p.category}: {p.value} ({kind})")

    start = date.today() + timedelta(days=30)
    member = MemberContext(
        start_date=start,
        end_date=start + timedelta(days=args.days - 1),
        budget=args.budget,
        preferences=preferences,
    )
    proposal = propose_trip(llm, catalogue, member)

    destinations = {d.id: d.name for d in catalogue.destinations}
    activities = {a.id: a.name for d in catalogue.destinations for a in d.activities}
    print(f"\nProposal for {args.days} days, budget ₹{args.budget:,}:")
    for rank, choice in enumerate(proposal.choices, start=1):
        name = destinations[choice.destination_id]
        print(f"\n{rank}. {name}: about ₹{choice.estimated_cost:,}\n   {choice.reason}")
        for a in choice.activities:
            label = "flexible" if a.flexible else "important"
            print(f"   - {activities[a.activity_id]} [{label}]: {a.reason}")
    if proposal.unverified_constraints:
        print("\nPlease check yourself:", "; ".join(proposal.unverified_constraints))


if __name__ == "__main__":
    try:
        main()
    except (LLMError, NoFeasibleOptionError, InvalidProposalError) as exc:
        sys.exit(f"Could not create a proposal: {exc}")
