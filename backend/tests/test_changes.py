"""Leaving groups, removing members, and changing or deleting trips."""

import pytest

from app.agents.llm import LLMError
from tests.test_api import DATES, Member, decide, extracted
from tests.test_api import asha as asha  # noqa: F401  (fixtures)
from tests.test_api import client as client  # noqa: F401
from tests.test_api import llm as llm  # noqa: F401
from tests.test_api import ravi as ravi  # noqa: F401
from tests.test_api import trip as trip  # noqa: F401

pytestmark = pytest.mark.integration


def group_of(member):
    return f"/groups/{member('GET', '/groups')[0]['id']}"


def names(member, group):
    return [m["name"] for m in member("GET", f"{group}/members")]


def test_removing_a_silent_member_unblocks_the_trip(asha, ravi, trip):
    asha("POST", f"{trip}/negotiation")
    before = asha("GET", f"{trip}/itinerary")
    decide(asha, trip, approved=True)

    asha("DELETE", f"{group_of(asha)}/members/{ravi.id}")

    after = asha("GET", f"{trip}/itinerary")
    assert asha("GET", trip)["status"] == "finalized"
    assert [a["user_id"] for a in after["approvals"]] == [asha.id]
    assert float(after["total_cost"]) == float(before["total_cost"]) / 2
    ravi("GET", trip, expect=404)
    assert ravi("GET", "/groups") == []


def test_removal_does_not_approve_for_members_who_have_not_answered(asha, ravi, trip):
    asha("POST", f"{trip}/negotiation")
    decide(ravi, trip, approved=True)

    ravi("DELETE", f"{group_of(ravi)}/members/{ravi.id}")

    assert asha("GET", trip)["status"] == "awaiting_approval"
    assert decide(asha, trip, approved=True)["outcome"] == "finalized"


def test_a_missing_budget_no_longer_blocks_after_leaving(client, asha, trip):
    zoya = Member(client, "zoya")
    group = group_of(asha)
    asha("POST", f"{group}/members", {"email": zoya.email})
    asha("POST", f"{trip}/negotiation", expect=409)

    zoya("DELETE", f"{group}/members/{zoya.id}")

    asha("POST", f"{trip}/negotiation")


def test_members_who_come_back_start_without_their_old_budget(asha, ravi, trip):
    group = group_of(asha)
    ravi("DELETE", f"{group}/members/{ravi.id}")
    asha("POST", f"{group}/members", {"email": ravi.email})

    assert ravi("GET", f"{trip}/budget") is None


def test_only_the_owner_removes_others(client, asha, ravi, trip):
    group, outsider = group_of(asha), Member(client, "outsider")

    ravi("DELETE", f"{group}/members/{asha.id}", expect=403)
    outsider("DELETE", f"{group}/members/{asha.id}", expect=404)
    asha("DELETE", f"{group}/members/{outsider.id}", expect=404)
    assert names(asha, group) == ["asha", "ravi"]


def test_the_group_gets_a_new_owner_and_ends_with_its_last_member(asha, ravi, trip):
    group = group_of(asha)
    asha("DELETE", f"{group}/members/{asha.id}")
    assert ravi("GET", f"{group}/members") == [
        {"user_id": ravi.id, "name": "ravi", "role": "owner"}
    ]

    ravi("DELETE", f"{group}/members/{ravi.id}")
    ravi("GET", f"{group}/members", expect=404)
    ravi("GET", trip, expect=404)


def test_nobody_leaves_and_nothing_changes_during_a_negotiation(db, asha, trip):
    from app.models import Trip

    db.get(Trip, int(trip.split("/")[-1])).status = "negotiating"
    db.commit()

    asha("DELETE", f"{group_of(asha)}/members/{asha.id}", expect=409)
    asha("PUT", trip, {"title": "New", **DATES}, expect=409)
    asha("DELETE", trip, expect=409)


def test_new_dates_make_the_old_itinerary_invalid_but_a_new_name_does_not(asha, ravi, trip):
    asha("POST", f"{trip}/negotiation")
    version = asha("GET", f"{trip}/itinerary")["version_id"]

    assert ravi("PUT", trip, {"title": "Hampi", **DATES})["status"] == "awaiting_approval"
    changed = ravi("PUT", trip, {"title": "Hampi", **DATES, "end_date": "2027-01-03"})

    assert (changed["title"], changed["status"]) == ("Hampi", "planning")
    decide(asha, trip, approved=True, version_id=version, expect=409)
    asha("POST", f"{trip}/negotiation")
    assert asha("GET", trip)["status"] == "awaiting_approval"


def test_feedback_survives_a_change_of_dates_but_not_its_author(asha, ravi, trip, llm):
    asha("POST", f"{trip}/negotiation")
    decide(ravi, trip, feedback="More nature")
    asha("PUT", trip, {"title": "Hampi", **DATES, "end_date": "2027-01-03"})
    llm.feedback = [extracted("nature")]
    asha("POST", f"{trip}/negotiation")
    trip_id = trip.split("/")[-1]
    saved = ravi("GET", f"/me/preferences?trip_id={trip_id}")
    assert [p["value"] for p in saved if p["trip_id"]] == ["nature"]

    decide(ravi, trip, feedback="More beach")
    asha("PUT", trip, {"title": "Hampi", **DATES})
    ravi("DELETE", f"{group_of(ravi)}/members/{ravi.id}")
    asha("POST", f"{trip}/negotiation")
    assert ravi("GET", "/me/preferences") == [p for p in saved if not p["trip_id"]]


def test_a_group_budget_that_blocks_everything_can_be_corrected(asha, trip):
    asha("PUT", trip, {"title": "Winter", **DATES, "group_budget": 100})
    asha("POST", f"{trip}/negotiation")
    assert asha("GET", trip)["status"] == "failed"

    asha("PUT", trip, {"title": "Winter", **DATES, "group_budget": None})
    asha("POST", f"{trip}/negotiation")
    assert asha("GET", trip)["status"] == "awaiting_approval"


def test_only_the_owner_deletes_a_trip_and_memories_stay(client, asha, ravi, trip):
    asha("POST", f"{trip}/negotiation")
    for member in (asha, ravi):
        decide(member, trip, approved=True)
    trip_id = int(trip.split("/")[-1])
    asha("POST", "/me/memories", {"contents": ["Loved it"], "trip_id": trip_id})

    ravi("DELETE", trip, expect=403)
    Member(client, "outsider")("DELETE", trip, expect=404)
    asha("DELETE", trip)

    asha("GET", trip, expect=404)
    [memory] = asha("GET", "/me/memories")
    assert (memory["content"], memory["source_trip_id"]) == ("Loved it", None)


def test_a_retry_does_not_count_the_same_feedback_twice(asha, ravi, trip, llm):
    asha("POST", f"{trip}/negotiation")
    decide(asha, trip, approved=True)
    llm.feedback = [extracted("nature")]
    original = llm.generate

    def fail_after_reading_feedback(system, prompt, output_type):
        if output_type.__name__ == "ExtractedPreferences":
            return original(system, prompt, output_type)
        raise LLMError("down")

    llm.generate = fail_after_reading_feedback
    decide(ravi, trip, feedback="More nature")
    assert asha("GET", trip)["status"] == "failed"
    asha("POST", f"{trip}/negotiation")
    llm.generate = original
    asha("POST", f"{trip}/negotiation")

    trip_id = trip.split("/")[-1]
    saved = ravi("GET", f"/me/preferences?trip_id={trip_id}")
    assert [p["weight"] for p in saved if p["trip_id"]] == [4]
