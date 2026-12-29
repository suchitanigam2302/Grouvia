import pytest

from app.algorithms.satisfaction import group_satisfaction, is_acceptable, score_member
from app.catalogue import get_catalogue
from app.schemas.plan import MemberScore
from tests.helpers import member, pref

DESTINATIONS = {d.id: d for d in get_catalogue().destinations}


def score(who, destination_id, *activity_ids):
    destination = DESTINATIONS[destination_id]
    return score_member(
        1, who, destination, [a for a in destination.activities if a.id in activity_ids]
    )


def scores(*values):
    return [MemberScore(user_id=i, satisfaction=v, parts={}) for i, v in enumerate(values)]


def test_known_score_calculated_by_hand():
    who = member(pref("activity", "beach"), pref("destination", "goa", "dislike"), budget=20000)

    result = score(who, "goa", "goa-palolem-beach")

    # activities 0.7, destination 0, budget 1 (9000 of 20000 is under 70%)
    # (0.50 x 0.7 + 0.20 x 0 + 0.15 x 1) / (0.50 + 0.20 + 0.15) = 0.588
    assert result.parts == {"activities": 0.7, "destination": 0, "budget": 1}
    assert result.satisfaction == pytest.approx(58.82)


def test_weights_decide_which_preference_matters_more():
    beach_first = member(
        pref("activity", "beach", weight=5), pref("activity", "trekking", weight=1)
    )
    trek_first = member(pref("activity", "beach", weight=1), pref("activity", "trekking", weight=5))

    beach_trip = ("goa", "goa-palolem-beach", "goa-baga-beach")

    assert (
        score(beach_first, *beach_trip).satisfaction > score(trek_first, *beach_trip).satisfaction
    )


def test_disliked_activities_lower_the_score_by_their_share():
    who = member(pref("activity", "crowded", "dislike"))

    assert score(who, "goa", "goa-palolem-beach").parts["activities"] == 1
    assert score(who, "goa", "goa-palolem-beach", "goa-baga-beach").parts["activities"] == 0.5
    assert score(who, "goa", "goa-baga-beach").parts["activities"] == 0


def test_budget_comfort_falls_from_one_to_a_half():
    # Hampi with one free activity costs 5700
    def comfort(budget):
        return score(member(budget=budget), "hampi", "hampi-matanga").parts["budget"]

    assert comfort(20000) == 1
    assert comfort(5700) == 0.5
    assert 0.5 < comfort(6500) < 1


def test_parts_without_preferences_are_left_out():
    result = score(member(), "hampi", "hampi-matanga")

    assert result.parts == {"budget": 1}
    assert result.satisfaction == 100


def test_unhappy_member_pulls_the_group_score_down():
    # The average of the first group is 70, but it hides someone at 20.
    assert group_satisfaction(scores(95, 95, 20)) == 50
    assert group_satisfaction(scores(70, 70, 70)) == 70


@pytest.mark.parametrize(
    ("values", "expected"), [((80, 80), True), ((100, 100, 49), False), ((60, 60), False)]
)
def test_acceptable_needs_both_limits(values, expected):
    assert is_acceptable(scores(*values)) is expected
