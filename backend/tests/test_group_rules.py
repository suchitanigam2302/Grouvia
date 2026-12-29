from decimal import Decimal

from app.algorithms.group_rules import (
    activity_hours_limit,
    common_options,
    find_conflicts,
    find_plan_problems,
    rank_plans,
    spending_limit,
)
from app.catalogue import get_catalogue
from app.schemas.plan import PlanDraft, ScoredPlan
from tests.helpers import member, pref

CATALOGUE = get_catalogue()


def plan(destination_id, *activity_ids):
    return PlanDraft(destination_id=destination_id, activity_ids=activity_ids, compromise="")


def problems(members, draft, group_budget=None):
    options = common_options(CATALOGUE, members, group_budget)
    return find_plan_problems(draft, options, members, group_budget)


def test_options_respect_every_members_hard_constraints():
    members = {
        1: member(pref("food", "jain", hard=True)),
        2: member(pref("activity", "crowded", "dislike", hard=True)),
    }

    options = common_options(CATALOGUE, members, None)

    assert {d.id for d in options} == {"jaipur", "rishikesh", "udaipur", "hampi"}
    assert not any("crowded" in a.tags for d in options for a in d.activities)


def test_opposite_hard_constraints_leave_no_options():
    members = {
        1: member(pref("destination", "goa", hard=True)),
        2: member(pref("destination", "goa", "dislike", hard=True)),
    }

    assert common_options(CATALOGUE, members, None) == []


def test_lowest_budget_or_group_budget_limits_the_plan():
    members = {1: member(budget=9000), 2: member(budget=20000)}

    assert spending_limit(members, None) == 9000
    assert spending_limit(members, Decimal(12000)) == 6000
    # Hampi with the coracle ride costs 6200 per person
    assert problems(members, plan("hampi", "hampi-coracle")) == []
    assert "limit is 6000" in problems(members, plan("hampi", "hampi-coracle"), Decimal(12000))[0]


def test_hours_use_the_average_pace_unless_a_limit_is_hard():
    packed, relaxed = pref("pace", "packed"), pref("pace", "relaxed")
    hard_relaxed = pref("pace", "relaxed", hard=True)

    assert activity_hours_limit({1: member(packed), 2: member(relaxed)}) == 7 * 4
    assert activity_hours_limit({1: member(packed), 2: member(hard_relaxed)}) == 5 * 4


def test_invalid_plans_are_explained():
    members = {1: member(), 2: member(pref("activity", "trekking", hard=True))}

    assert "not in the options" in problems(members, plan("paris", "louvre"))[0]
    assert "goa-scuba" in problems(members, plan("hampi", "goa-scuba"))[0]
    found = problems(members, plan("hampi", "hampi-coracle", "hampi-coracle"))
    assert "more than once" in found[0]
    assert "trekking" in found[1]


def test_conflicts_name_both_sides():
    members = {
        1: member(pref("activity", "crowded"), pref("pace", "packed")),
        2: member(pref("activity", "crowded", "dislike"), pref("pace", "relaxed")),
        3: member(pref("activity", "beach")),
    }

    found = [(c.value, c.wanted_by, c.unwanted_by) for c in find_conflicts(members)]

    assert found == [("crowded", [1], [2]), ("packed", [1], [2])]


def test_plans_with_objections_rank_last():
    def scored(activity_id, group_score):
        return ScoredPlan(
            **plan("goa", activity_id).model_dump(),
            cost_per_person=1,
            member_scores=[],
            group_score=group_score,
            fairness=1,
            selection_score=group_score,
        )

    ranked = rank_plans([scored("a", 90), scored("b", 60), scored("c", 70)], {"a"})

    assert [p.activity_ids[0] for p in ranked] == ["c", "b", "a"]
