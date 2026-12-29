from decimal import Decimal

from app.algorithms.conflict_resolver import find_blockers, find_compromises
from app.algorithms.group_rules import common_options, find_plan_problems
from app.catalogue import get_catalogue
from tests.helpers import member, pref

CATALOGUE = get_catalogue()


def compromises(members, avoid=frozenset(), priorities=None):
    options = common_options(CATALOGUE, members, None)
    plans = find_compromises(options, members, None, priorities or {}, set(avoid))
    assert all(find_plan_problems(p, options, members, None) == [] for p in plans)
    return plans


def test_finds_a_plan_that_satisfies_opposite_wishes():
    members = {
        1: member(pref("activity", "beach", weight=5)),
        2: member(pref("activity", "heritage", weight=5), pref("activity", "crowded", "dislike")),
    }

    best = compromises(members)[0]

    assert min(s.satisfaction for s in best.member_scores) > 80


def test_offers_different_destinations_best_first():
    plans = compromises({1: member(pref("activity", "nature"))})

    assert len({p.destination_id for p in plans}) == 3
    scores = [p.selection_score for p in plans]
    assert scores == sorted(scores, reverse=True)


def test_avoided_activities_are_never_suggested():
    boats = {"goa-river-cruise", "udaipur-lake-pichola", "kerala-houseboat"}

    plans = compromises({1: member(pref("activity", "relaxation"))}, avoid=boats)

    assert not boats & {i for p in plans for i in p.activity_ids}


def test_priority_moves_the_best_plan_towards_that_member():
    members = {
        1: member(pref("destination", "goa", weight=5)),
        2: member(pref("destination", "manali", weight=5)),
    }

    assert compromises(members, priorities={1: 1.3})[0].destination_id == "goa"
    assert compromises(members, priorities={2: 1.3})[0].destination_id == "manali"


def test_blockers_name_every_single_limit_that_would_help():
    members = {
        1: member(pref("destination", "goa", hard=True)),
        2: member(pref("destination", "goa", "dislike", hard=True)),
    }

    assert [(b.user_id, b.limit) for b in find_blockers(CATALOGUE, members, None)] == [
        (1, "like destination: goa"),
        (2, "dislike destination: goa"),
    ]


def test_blockers_include_member_and_group_budgets():
    small = {1: member(budget=100), 2: member()}
    normal = {1: member(), 2: member()}

    assert [(b.user_id, b.limit) for b in find_blockers(CATALOGUE, small, None)] == [(1, "budget")]
    group = find_blockers(CATALOGUE, normal, Decimal(100))
    assert [(b.user_id, b.limit) for b in group] == [(None, "group budget")]


def test_no_single_blocker_when_two_limits_are_impossible():
    assert find_blockers(CATALOGUE, {1: member(budget=100), 2: member(budget=100)}, None) == []


def test_catalogue_stays_small_enough_to_check_every_plan():
    assert max(len(d.activities) for d in CATALOGUE.destinations) <= 10
