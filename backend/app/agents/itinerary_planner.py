"""Itinerary Planner: arranges the agreed activities into days."""

import json

from app.agents.llm import StructuredLLM
from app.algorithms.scheduling import travel_minutes
from app.catalogue import Activity
from app.schemas.itinerary import ItineraryDraft

SYSTEM_PROMPT = """You arrange a group's activities into a day-by-day itinerary.

Rules:
- Use every activity exactly once, with its exact ID.
- Use day numbers from 1 to the number of days. Days without activities are fine.
- start_time is the ideal start. Choose what suits the activity: sunrise activities early,
  sunset activities so that they include about 17:30 to 18:30, food walks and nightlife in the
  evening, treks in the morning.
- The activity must start and finish within its opening hours.
- Leave at least travel_minutes between activities on the same day.
- Put nearby activities on the same day, and avoid more than 180 travel minutes a day.
- Stay within hours_per_day, unless a single longer activity fills the day.
- Balance the days. Put nothing strenuous right after another strenuous activity.
"""


def arrange_days(
    llm: StructuredLLM,
    activities: list[Activity],
    days: int,
    hours_per_day: float,
    problems: list[str],
) -> ItineraryDraft:
    """Ask for a draft. problems describes what was wrong with the previous one."""
    data = {
        "days": days,
        "hours_per_day": hours_per_day,
        "activities": [
            {
                "activity_id": a.id,
                "name": a.name,
                "tags": sorted(a.tags),
                "hours": a.duration_hours,
                "open": f"{a.open_from:%H:%M}-{a.open_until:%H:%M}",
                "travel_minutes": {b.id: travel_minutes(a, b) for b in activities if b.id != a.id},
            }
            for a in activities
        ],
    }
    if problems:
        data["fix_these_problems_from_your_last_answer"] = problems
    return llm.generate(SYSTEM_PROMPT, json.dumps(data), ItineraryDraft)
