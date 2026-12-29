from decimal import Decimal

from app.algorithms.proposal_rules import (
    allowed_destinations,
    estimate_cost,
    find_problems,
    hours_per_day,
    unverified_constraints,
)
from app.catalogue import get_catalogue
from tests.helpers import choice, member, pref

CATALOGUE = get_catalogue()


def allowed_ids(who):
    return {d.id for d in allowed_destinations(CATALOGUE, who)}


def problems(who, proposed):
    return find_problems(proposed, allowed_destinations(CATALOGUE, who), who)


def test_cost_uses_one_night_less_than_days():
    goa = CATALOGUE.destinations[0]
    scuba = [a for a in goa.activities if a.id == "goa-scuba"]

    # 3 nights x 1800 + 4 days x 900 + 3500
    assert estimate_cost(goa, scuba, days=4) == Decimal(12500)


def test_hard_dislike_removes_activities_but_soft_dislike_does_not():
    def tags(who):
        return {
            t for d in allowed_destinations(CATALOGUE, who) for a in d.activities for t in a.tags
        }

    assert "crowded" not in tags(member(pref("activity", "crowded", "dislike", hard=True)))
    assert "crowded" in tags(member(pref("activity", "crowded", "dislike")))


def test_hard_food_destination_and_budget_rules_filter_destinations():
    assert "andaman" not in allowed_ids(member(pref("food", "jain", hard=True)))
    assert allowed_ids(member(pref("destination", "goa", hard=True))) == {"goa"}
    assert "goa" not in allowed_ids(member(pref("destination", "goa", "dislike", hard=True)))
    # Hampi costs 3 x 1100 + 4 x 600 = 5700 before activities
    assert allowed_ids(member(budget=5700)) == {"hampi"}
    assert allowed_ids(member(budget=5699)) == set()


def test_valid_choice_has_no_problems():
    assert problems(member(), choice("hampi", "hampi-matanga")) == []


def test_invented_or_misplaced_ids_are_reported():
    assert "not in the allowed list" in problems(member(), choice("paris", "louvre"))[0]
    assert "goa-scuba" in problems(member(), choice("hampi", "goa-scuba"))[0]


def test_over_budget_is_reported_and_exact_budget_is_accepted():
    # 5700 + 500 for the coracle ride
    assert problems(member(budget=6200), choice("hampi", "hampi-coracle")) == []
    assert "budget" in problems(member(budget=6199), choice("hampi", "hampi-coracle"))[0]


def test_missing_required_activity_type_is_reported():
    who = member(pref("activity", "trekking", hard=True))

    assert "trekking" in problems(who, choice("hampi", "hampi-coracle"))[0]


def test_pace_limits_activity_hours():
    relaxed = member(pref("pace", "relaxed"), days=1)

    assert hours_per_day(relaxed.preferences) == 5
    assert "limit is 5" in problems(relaxed, choice("hampi", "hampi-cycling", "hampi-matanga"))[0]


def test_constraints_without_data_are_listed_for_a_person_to_check():
    preferences = [
        pref("other", "peanut allergy", "dislike", hard=True),
        pref("other", "likes trains"),
        pref("food", "vegetarian", hard=True),
    ]

    assert unverified_constraints(preferences) == ["dislike: peanut allergy"]
