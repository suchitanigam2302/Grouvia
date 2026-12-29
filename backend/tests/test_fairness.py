import pytest

from app.algorithms.fairness import fairness_index, priorities_from_history, selection_score
from app.algorithms.satisfaction import group_satisfaction
from app.schemas.plan import MemberScore


def scores(*values):
    return [MemberScore(user_id=i, satisfaction=v, parts={}) for i, v in enumerate(values)]


@pytest.mark.parametrize(
    ("values", "expected"),
    [((70, 70, 70), 1), ((95, 95, 20), 0.797), ((100, 0, 0, 0), 0.25), ((0, 0), 1)],
)
def test_fairness_index(values, expected):
    assert fairness_index(scores(*values)) == expected


def test_without_history_everyone_is_equal():
    assert priorities_from_history([0, 1], []) == {0: 1, 1: 1}


def test_priority_grows_with_the_gap_and_is_limited():
    # Averages are 60, so member 0 was 20 below and member 1 was 20 above.
    assert priorities_from_history([0, 1], [{0: 40, 1: 80}]) == {0: 1.2, 1: 1}
    assert priorities_from_history([0, 1], [{0: 0, 1: 100}])[0] == 1.3


def test_good_and_bad_trips_balance_out_and_new_members_are_neutral():
    history = [{0: 40, 1: 80}, {0: 80, 1: 40}]

    assert priorities_from_history([0, 1, 2], history) == {0: 1, 1: 1, 2: 1}


def test_priority_changes_which_plan_wins():
    favours_first, favours_second = scores(80, 60), scores(60, 80)

    assert selection_score(favours_first, {}) == selection_score(favours_second, {})
    second_lost_before = {1: 1.3}
    assert selection_score(favours_second, second_lost_before) > selection_score(
        favours_first, second_lost_before
    )


def test_without_priorities_the_selection_score_is_the_group_score():
    assert selection_score(scores(90, 50), {}) == group_satisfaction(scores(90, 50))
