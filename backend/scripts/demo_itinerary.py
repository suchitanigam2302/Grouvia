"""Turn a plan into a day-by-day itinerary with the real Gemini API. Nothing is saved.

From the backend folder:
    uv run python -m scripts.demo_itinerary
    uv run python -m scripts.demo_itinerary --destination jaipur
"""

import argparse
import sys

from app.agents.llm import LLMError, get_llm
from app.algorithms.conflict_resolver import find_compromises
from app.algorithms.group_rules import common_options, hours_per_day_limit, trip_days
from app.algorithms.scheduling import schedule_with_python, travel_minutes
from app.catalogue import get_catalogue
from app.graph.itinerary_graph import create_itinerary
from scripts.demo_negotiation import make_tasks


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    catalogue = get_catalogue()
    places = {d.id: d for d in catalogue.destinations}
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", choices=places, default="goa")
    place = places[parser.parse_args().destination]
    activities = {a.id: a for a in place.activities}

    members = {t.user_id: t.context for t in make_tasks()}
    options = [d for d in common_options(catalogue, members, None) if d.id == place.id]
    # Skip the agents to save time: the search finds the best plan for this destination.
    plan = find_compromises(options, members, None, {}, avoid=set())[0]

    def show(title, items) -> None:
        print(f"\n{title}")
        previous = None
        for item in sorted(items, key=lambda i: (i.day_number, i.start_time)):
            activity = activities[item.activity_id]
            if previous is None or previous.day_number != item.day_number:
                print(f"  Day {item.day_number}")
            else:
                minutes = travel_minutes(activities[previous.activity_id], activity)
                print(f"      about {minutes} min travel")
            print(f"    {item.start_time:%H:%M}-{item.end_time:%H:%M}  {activity.name}")
            previous = item

    result = create_itinerary(get_llm(), catalogue, plan, members, None, {}, set())
    print(f"{place.name}: ₹{result['plan'].cost_per_person:,} per person")
    show(
        f"Itinerary (planned by {result['planned_by']}, {result['attempts']} attempt)",
        result["items"],
    )
    fallback = schedule_with_python(
        result["activities"], trip_days(members), hours_per_day_limit(members)
    )
    show("For comparison, Python's own schedule", fallback)


if __name__ == "__main__":
    try:
        main()
    except LLMError as exc:
        sys.exit(f"Demo stopped: {exc}")
