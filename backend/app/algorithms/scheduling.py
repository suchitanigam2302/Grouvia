"""Turns activities into a timetable and checks it. No LLM is involved."""

from collections import defaultdict
from datetime import time
from math import asin, ceil, cos, radians, sin, sqrt

from app.catalogue import Activity
from app.schemas.itinerary import ItineraryDraft, ScheduledItem

ROAD_FACTOR = 1.3  # roads are longer than a straight line
AVERAGE_SPEED_KMH = 30
BUFFER_MINUTES = 10  # parking, tickets, finding each other
MAX_TRAVEL_MINUTES = 180  # per day, between activities
DEFAULT_START = 9 * 60
LAST_MINUTE = 24 * 60 - 1

# An activity with the minute of the day at which it would ideally start
Wish = tuple[Activity, int]


def travel_minutes(a: Activity, b: Activity) -> int:
    """Estimated travel time, rounded up to 5 minutes. Not a real route."""
    lat1, lon1, lat2, lon2 = map(radians, (a.latitude, a.longitude, b.latitude, b.longitude))
    # Haversine formula: distance between two points on a sphere
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    distance_km = 2 * 6371 * asin(sqrt(h)) * ROAD_FACTOR
    return 5 * ceil((distance_km / AVERAGE_SPEED_KMH * 60 + BUFFER_MINUTES) / 5)


def schedule_day(day_number: int, wishes: list[Wish]) -> list[ScheduledItem]:
    """Give each activity the time closest to its wish that opening hours and travel allow.

    An activity that no longer fits before closing is still returned; find_day_problems reports it.
    """
    items = []
    free_from = 0
    previous = None
    for activity, wish in wishes:
        if previous is not None:
            free_from += travel_minutes(previous, activity)
        latest = _minutes(activity.open_until) - _duration(activity)
        start = max(free_from, _minutes(activity.open_from), min(wish, latest))
        end = start + _duration(activity)
        items.append(
            ScheduledItem(
                day_number=day_number,
                activity_id=activity.id,
                start_time=_time(start),
                end_time=_time(end),
            )
        )
        free_from, previous = end, activity
    return items


def schedule_draft(draft: ItineraryDraft, activities: dict[str, Activity]) -> list[ScheduledItem]:
    """Calculate real times for the LLM's draft. Unknown IDs are left out and reported later."""
    wishes: dict[int, list[Wish]] = defaultdict(list)
    for item in draft.items:
        if item.activity_id in activities:
            wish = _minutes(time.fromisoformat(item.start_time))
            wishes[item.day_number].append((activities[item.activity_id], wish))
    items = []
    for day_number in sorted(wishes):
        in_order = sorted(wishes[day_number], key=lambda pair: pair[1])
        items += schedule_day(day_number, in_order)
    return items


def schedule_with_python(
    activities: list[Activity], days: int, hours_per_day: float
) -> list[ScheduledItem] | None:
    """Place activities one by one where they add the least travel and keep days balanced.

    This greedy method is fast but not perfect: it may return None for a rare plan that a
    slower search could fit.
    """
    plan: dict[int, list[Wish]] = {day: [] for day in range(1, days + 1)}
    # The least flexible activities choose first.
    for activity in sorted(activities, key=lambda a: (_flexibility(a), a.id)):
        options = []
        for day, existing in plan.items():
            for position in range(len(existing) + 1):
                candidate = [*existing[:position], (activity, DEFAULT_START), *existing[position:]]
                scheduled = schedule_day(day, candidate)
                by_id = {a.id: a for a, _ in candidate}
                if not find_day_problems(scheduled, by_id, hours_per_day):
                    busy = sum(_duration(a) for a, _ in existing)
                    cost = _day_travel([a for a, _ in candidate]) + busy
                    options.append((cost, day, position, candidate))
        if not options:
            return None
        _, day, _, best = min(options, key=lambda option: option[:3])
        plan[day] = best
    return [item for day, wishes in plan.items() for item in schedule_day(day, wishes)]


def find_schedule_problems(
    items: list[ScheduledItem], activities: list[Activity], days: int, hours_per_day: float
) -> list[str]:
    """Feasibility check of a whole timetable. An empty list means it is valid."""
    by_id = {a.id: a for a in activities}
    planned = [i.activity_id for i in items]
    problems = []
    if missing := sorted(set(by_id) - set(planned)):
        problems.append(f"Missing activities: {missing}.")
    if repeated := sorted({i for i in planned if planned.count(i) > 1}):
        problems.append(f"Activities planned more than once: {repeated}.")
    per_day: dict[int, list[ScheduledItem]] = defaultdict(list)
    for item in items:
        per_day[item.day_number].append(item)
    for day_number, day_items in sorted(per_day.items()):
        if not 1 <= day_number <= days:
            problems.append(f"Day {day_number} is outside the {days}-day trip.")
        problems += find_day_problems(day_items, by_id, hours_per_day)
    return problems


def find_day_problems(
    items: list[ScheduledItem], activities: dict[str, Activity], hours_per_day: float
) -> list[str]:
    if not items:
        return []
    day = f"Day {items[0].day_number}"
    problems = []
    for item in items:
        activity = activities[item.activity_id]
        if item.start_time < activity.open_from or item.end_time > activity.open_until:
            problems.append(
                f"{day}: {activity.id} would run {item.start_time:%H:%M}-{item.end_time:%H:%M}, "
                f"but it is open {activity.open_from:%H:%M}-{activity.open_until:%H:%M}."
            )
    for before, after in zip(items, items[1:], strict=False):
        needed = travel_minutes(activities[before.activity_id], activities[after.activity_id])
        if _minutes(after.start_time) - _minutes(before.end_time) < needed:
            problems.append(
                f"{day}: {needed} minutes are needed between {before.activity_id} "
                f"and {after.activity_id}."
            )
    chosen = [activities[i.activity_id] for i in items]
    if _day_travel(chosen) > MAX_TRAVEL_MINUTES:
        problems.append(f"{day}: too much travel ({_day_travel(chosen)} minutes).")
    hours = sum(a.duration_hours for a in chosen)
    # One long activity, such as a full-day trek, may fill a day by itself.
    if len(chosen) > 1 and hours > hours_per_day:
        problems.append(f"{day}: {hours} activity hours, but the limit is {hours_per_day:.1f}.")
    return problems


def _day_travel(activities: list[Activity]) -> int:
    return sum(travel_minutes(a, b) for a, b in zip(activities, activities[1:], strict=False))


def _flexibility(activity: Activity) -> int:
    return _minutes(activity.open_until) - _minutes(activity.open_from) - _duration(activity)


def _duration(activity: Activity) -> int:
    return round(activity.duration_hours * 60)


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _time(minutes: int) -> time:
    minutes = min(minutes, LAST_MINUTE)
    return time(minutes // 60, minutes % 60)
