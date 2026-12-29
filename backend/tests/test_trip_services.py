from datetime import date

import pytest
from pydantic import ValidationError

from app.schemas.group import GroupCreate, GroupMemberAdd
from app.schemas.trip import BudgetInput, TripCreate
from app.services.errors import ConflictError, NotFoundError
from app.services.groups import add_member, create_group
from app.services.preferences import (
    delete_preference,
    effective_preferences,
    list_preferences,
    save_preference,
)
from app.services.trips import build_member_context, create_trip, get_trip, set_budget
from tests.helpers import pref

TRIP = TripCreate(title="Winter trip", start_date=date(2027, 1, 1), end_date=date(2027, 1, 4))


def test_invalid_trip_dates_are_rejected():
    with pytest.raises(ValidationError):
        TripCreate(title="Bad", start_date=date(2027, 1, 4), end_date=date(2027, 1, 1))
    with pytest.raises(ValidationError):
        TripCreate(title="Long", start_date=date(2027, 1, 1), end_date=date(2027, 3, 1))


def test_unknown_preference_value_is_rejected():
    with pytest.raises(ValidationError):
        pref("activity", "moonwalking")


@pytest.fixture
def setup(db, make_user):
    asha, ravi, outsider = make_user("asha"), make_user("ravi"), make_user("outsider")
    group = create_group(db, asha.id, GroupCreate(name="Friends"))
    add_member(db, group.id, asha.id, GroupMemberAdd(email=ravi.email))
    return asha, ravi, outsider, create_trip(db, group.id, asha.id, TRIP)


@pytest.mark.integration
def test_outsider_cannot_use_the_trip(db, setup):
    _, _, outsider, trip = setup

    with pytest.raises(NotFoundError):
        get_trip(db, trip.id, outsider.id)
    with pytest.raises(NotFoundError):
        set_budget(db, trip.id, outsider.id, BudgetInput(amount=100))
    with pytest.raises(NotFoundError):
        save_preference(db, outsider.id, pref("food", "vegan"), trip.id)


@pytest.mark.integration
def test_saving_a_preference_again_updates_it(db, setup):
    asha = setup[0]
    save_preference(db, asha.id, pref("activity", "beach", weight=2))
    save_preference(db, asha.id, pref("activity", "beach", "dislike", weight=5))

    rows = list_preferences(db, asha.id)

    assert [(r.sentiment, r.weight) for r in rows] == [("dislike", 5)]


@pytest.mark.integration
def test_trip_preferences_replace_permanent_ones_for_that_trip_only(db, setup):
    asha, _, _, trip = setup
    save_preference(db, asha.id, pref("activity", "beach", "dislike"))
    save_preference(db, asha.id, pref("pace", "relaxed"))
    save_preference(db, asha.id, pref("activity", "beach", "like"), trip.id)
    save_preference(db, asha.id, pref("pace", "packed"), trip.id)

    for_trip = {(p.value, p.sentiment) for p in effective_preferences(db, asha.id, trip.id)}
    permanent = {(p.value, p.sentiment) for p in list_preferences(db, asha.id)}

    assert for_trip == {("beach", "like"), ("packed", "like")}
    assert permanent == {("beach", "dislike"), ("relaxed", "like")}


@pytest.mark.integration
def test_member_cannot_delete_another_members_preference(db, setup):
    asha, ravi, _, _ = setup
    save_preference(db, asha.id, pref("food", "vegan"))
    preference_id = list_preferences(db, asha.id)[0].id

    with pytest.raises(NotFoundError):
        delete_preference(db, ravi.id, preference_id)
    delete_preference(db, asha.id, preference_id)

    assert list_preferences(db, asha.id) == []


@pytest.mark.integration
def test_context_has_the_latest_budget_and_only_the_members_own_data(db, setup):
    asha, ravi, _, trip = setup
    save_preference(db, asha.id, pref("food", "vegan"))
    save_preference(db, ravi.id, pref("activity", "nightlife"))
    set_budget(db, trip.id, asha.id, BudgetInput(amount=9000))
    set_budget(db, trip.id, asha.id, BudgetInput(amount=12000))

    context = build_member_context(db, trip.id, asha.id)

    assert (context.budget, context.days) == (12000, 4)
    assert [p.value for p in context.preferences] == ["vegan"]


@pytest.mark.integration
def test_context_needs_a_budget(db, setup):
    asha, _, _, trip = setup

    with pytest.raises(ConflictError):
        build_member_context(db, trip.id, asha.id)
