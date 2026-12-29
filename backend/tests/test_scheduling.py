from datetime import time

import pytest

from app.algorithms.group_rules import find_plan_problems
from app.algorithms.scheduling import (
    find_schedule_problems,
    schedule_day,
    schedule_draft,
    schedule_with_python,
    travel_minutes,
)
from app.catalogue import get_catalogue
from app.schemas.itinerary import ItineraryDraft, ScheduledItem
from app.schemas.plan import PlanDraft
from tests.helpers import member

CATALOGUE = get_catalogue()
ACTIVITIES = {a.id: a for d in CATALOGUE.destinations for a in d.activities}


def pick(*ids):
    return [ACTIVITIES[i] for i in ids]


def item(activity_id, start, end, day=1):
    return ScheduledItem(
        day_number=day,
        activity_id=activity_id,
        start_time=time.fromisoformat(start),
        end_time=time.fromisoformat(end),
    )


def times(items):
    return [(i.activity_id, f"{i.start_time:%H:%M}", f"{i.end_time:%H:%M}") for i in items]


def test_travel_time_grows_with_distance_and_is_the_same_both_ways():
    fort, palace, beach = pick("jaipur-amber-fort", "jaipur-city-palace", "goa-baga-beach")

    assert 15 <= travel_minutes(fort, palace) <= 45
    assert travel_minutes(fort, palace) == travel_minutes(palace, fort)
    assert travel_minutes(fort, beach) > 1000


def test_day_starts_at_the_wish_and_then_waits_for_travel():
    fort, palace = pick("jaipur-amber-fort", "jaipur-city-palace")
    travel = travel_minutes(fort, palace)

    items = schedule_day(1, [(fort, 9 * 60), (palace, 9 * 60)])

    assert times(items)[0] == ("jaipur-amber-fort", "09:00", "12:00")
    assert items[1].start_time == time(12, travel)


@pytest.mark.parametrize(("wish", "start"), [(3, "17:00"), (23, "19:00")])
def test_wish_is_moved_into_opening_hours(wish, start):
    cruise = pick("goa-river-cruise")[0]  # open 17:00-21:00, takes 2 hours

    assert times(schedule_day(1, [(cruise, wish * 60)]))[0][1] == start


def test_draft_is_sorted_and_unknown_ids_are_ignored():
    draft = ItineraryDraft(
        items=[
            {"day_number": 1, "activity_id": "goa-river-cruise", "start_time": "17:30"},
            {"day_number": 1, "activity_id": "goa-old-goa", "start_time": "10:00"},
            {"day_number": 1, "activity_id": "louvre", "start_time": "12:00"},
        ]
    )

    items = schedule_draft(draft, ACTIVITIES)

    assert [i.activity_id for i in items] == ["goa-old-goa", "goa-river-cruise"]


def test_checker_finds_every_kind_of_problem():
    def problems(items, *ids, days=4, hours=7):
        return " ".join(find_schedule_problems(items, pick(*ids), days, hours))

    fort, palace = "jaipur-amber-fort", "jaipur-city-palace"
    valid = [item(fort, "09:00", "12:00"), item(palace, "13:00", "16:00")]
    assert problems(valid, fort, palace) == ""
    assert "Missing" in problems(valid[:1], fort, palace)
    assert "more than once" in problems([valid[0], item(fort, "09:00", "12:00", day=2)], fort)
    assert "outside" in problems([item(fort, "09:00", "12:00", day=5)], fort)
    assert "it is open" in problems([item(fort, "05:00", "08:00")], fort)
    overlap = [item(fort, "09:00", "12:00"), item(palace, "12:00", "15:00")]
    assert "minutes are needed between" in problems(overlap, fort, palace)
    assert "limit is 5.0" in problems(valid, fort, palace, hours=5)
    far = [item("goa-dudhsagar", "07:00", "13:00"), item("goa-baga-beach", "19:00", "22:00")]
    assert "too much travel" in problems(far, "goa-dudhsagar", "goa-baga-beach", hours=12)


def test_one_long_activity_may_fill_a_relaxed_day():
    trek = pick("manali-hampta-day")  # 7 hours

    items = schedule_with_python(trek, days=1, hours_per_day=5)

    assert find_schedule_problems(items, trek, 1, 5) == []


@pytest.mark.parametrize("destination", CATALOGUE.destinations, ids=lambda d: d.id)
def test_python_schedule_is_always_valid(destination):
    activities = list(destination.activities)

    items = schedule_with_python(activities, days=7, hours_per_day=7)

    assert find_schedule_problems(items, activities, 7, 7) == []


def test_plans_that_cannot_be_scheduled_are_rejected_during_negotiation():
    # 6.5 of 7 hours fits by time, but the two places are too far apart for one day.
    plan = PlanDraft(
        destination_id="kerala",
        activity_ids=["kerala-marari-beach", "kerala-eravikulam"],
        compromise="",
    )

    def problems(days):
        return find_plan_problems(plan, list(CATALOGUE.destinations), {1: member(days=days)}, None)

    assert "do not fit into 1 days" in problems(days=1)[0]
    assert problems(days=2) == []
