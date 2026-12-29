from decimal import Decimal

import pytest

from app.agents.llm import LLMError, get_llm
from app.algorithms.budget_optimizer import optimize_plan
from app.algorithms.group_rules import common_options, hours_per_day_limit, score_plan
from app.algorithms.scheduling import find_schedule_problems
from app.catalogue import get_catalogue
from app.graph.itinerary_graph import NoFeasibleItineraryError, create_itinerary
from app.schemas.plan import PlanDraft
from tests.helpers import FakeLLM, member, pref

CATALOGUE = get_catalogue()
IDS = ["hampi-matanga", "hampi-coracle"]


def draft(*items):
    return {
        "items": [
            {"day_number": day, "activity_id": activity_id, "start_time": start}
            for day, activity_id, start in items
        ]
    }


GOOD = draft((1, "hampi-matanga", "05:30"), (2, "hampi-coracle", "16:00"))
INCOMPLETE = draft((1, "hampi-matanga", "05:30"))


def scored(members, *activity_ids, destination="hampi"):
    plan = PlanDraft(destination_id=destination, activity_ids=activity_ids, compromise="Fair")
    return score_plan(plan, list(CATALOGUE.destinations), members, {})


def create(llm, members=None, plan=None, group_budget=None, avoid=()):
    members = members or {1: member()}
    plan = plan or scored(members, *IDS)
    return create_itinerary(llm, CATALOGUE, plan, members, group_budget, {}, set(avoid))


def test_valid_draft_becomes_the_itinerary():
    result = create(FakeLLM(GOOD))

    assert (result["planned_by"], result["attempts"]) == ("llm", 1)
    assert [(i.day_number, f"{i.start_time:%H:%M}") for i in result["items"]] == [
        (1, "05:30"),
        (2, "16:00"),
    ]


def test_planner_gets_the_problems_and_tries_again():
    llm = FakeLLM(INCOMPLETE, GOOD)

    result = create(llm)

    assert (result["planned_by"], result["attempts"]) == ("llm", 2)
    assert "Missing activities: ['hampi-coracle']" in llm.prompts[1]


def test_python_takes_over_after_repeated_invalid_drafts():
    result = create(FakeLLM(INCOMPLETE, INCOMPLETE, INCOMPLETE))

    assert result["planned_by"] == "python"
    assert {i.activity_id for i in result["items"]} == set(IDS)


def test_python_takes_over_when_gemini_fails_and_the_reason_is_logged(caplog):
    class BrokenLLM:
        def generate(self, *_):
            raise LLMError("Gemini is busy")

    assert create(BrokenLLM())["planned_by"] == "python"
    assert "Gemini is busy" in caplog.text


def optimize(plan, members, avoid=()):
    options = common_options(CATALOGUE, members, None)
    return optimize_plan(plan, options, members, None, {}, set(avoid))


def test_valid_plan_is_not_changed():
    members = {1: member()}
    plan = scored(members, *IDS)

    assert optimize(plan, members).activity_ids == IDS


def test_smaller_budget_removes_as_little_as_possible():
    before = {1: member(pref("activity", "adventure"))}
    plan = scored(before, "hampi-matanga", "hampi-coracle", "hampi-bouldering")  # costs 7200
    after = {1: before[1].model_copy(update={"budget": Decimal(6800)})}

    result = optimize(plan, after)

    # Dropping either activity saves enough. The member likes adventure, so bouldering stays.
    assert set(result.activity_ids) == {"hampi-matanga", "hampi-bouldering"}
    assert result.cost_per_person <= 6800


def test_replacement_is_never_something_a_member_objected_to():
    members = {1: member(pref("activity", "relaxation", hard=True))}
    plan = scored(members, "hampi-matanga")  # has nothing relaxing, so it must change

    assert "hampi-coracle" in optimize(plan, members).activity_ids
    assert optimize(plan, members, avoid=["hampi-coracle"]) is None


def test_impossible_plan_stops_with_a_clear_error():
    plan = scored({1: member()}, *IDS)

    with pytest.raises(NoFeasibleItineraryError):
        create(FakeLLM(), members={1: member(budget=100)}, plan=plan)


@pytest.mark.live
def test_live_planner_gives_a_valid_itinerary_with_sensible_times():
    members = {1: member()}
    ids = ["jaipur-amber-fort", "jaipur-nahargarh", "jaipur-food-walk"]

    result = create(get_llm(), members, scored(members, *ids, destination="jaipur"))

    assert result["planned_by"] == "llm"
    limit = hours_per_day_limit(members)
    assert find_schedule_problems(result["items"], result["activities"], 4, limit) == []
    sunset = next(i for i in result["items"] if i.activity_id == "jaipur-nahargarh")
    assert sunset.start_time.hour >= 15
