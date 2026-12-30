"""Checks that PostgreSQL itself enforces the rules, whatever the Python code does."""

from datetime import date

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.models import AgentMemory, Group, MemberPreference, Trip, TripConstraint
from tests.conftest import alembic_config

pytestmark = pytest.mark.integration


@pytest.fixture
def trip(db, make_user):
    user = make_user("asha")
    group = Group(name="Friends", created_by=user.id)
    db.add(group)
    db.flush()
    trip = Trip(
        group_id=group.id, title="Goa", start_date=date(2027, 1, 1), end_date=date(2027, 1, 4)
    )
    db.add(trip)
    db.commit()
    return trip


def assert_rejected(db, row, constraint):
    db.add(row)
    with pytest.raises(IntegrityError) as error:
        db.flush()
    assert error.value.orig.diag.constraint_name == constraint
    db.rollback()


def preference(user, **changes):
    values = {"category": "food", "value": "vegetarian", "sentiment": "like"}
    return MemberPreference(user_id=user.id, **(values | changes))


def test_migrations_match_the_models(test_engine):
    with test_engine.connect() as connection:
        command.check(alembic_config(connection))


def test_migration_can_be_undone_and_reapplied(test_engine):
    with test_engine.connect() as connection:
        command.downgrade(alembic_config(connection), "base")
    with test_engine.connect() as connection:
        assert inspect(connection).get_table_names() == ["alembic_version"]
        connection.rollback()
        command.upgrade(alembic_config(connection), "head")
    with test_engine.connect() as connection:
        assert len(inspect(connection).get_table_names()) == 15  # 14 tables + alembic_version


def test_duplicate_permanent_preference_is_rejected(db, make_user):
    user = make_user("asha")
    db.add(preference(user))
    db.commit()

    assert_rejected(db, preference(user), "uq_member_preferences_user_id_trip_id_category_value")


def test_same_preference_can_be_permanent_and_trip_specific(db, trip, make_user):
    user = make_user("ravi")

    db.add_all([preference(user), preference(user, trip_id=trip.id)])
    db.flush()


@pytest.mark.parametrize("weight", [0, 6])
def test_weight_must_be_one_to_five(db, make_user, weight):
    row = preference(make_user("asha"), weight=weight)

    assert_rejected(db, row, "ck_member_preferences_weight_range")


def test_unknown_enum_text_is_rejected_by_the_database(db, trip):
    with pytest.raises(IntegrityError, match="ck_trips_status"):
        db.execute(text("UPDATE trips SET status = 'banana'"))


def test_trip_cannot_end_before_it_starts(db, trip):
    trip.end_date = date(2026, 12, 1)

    assert_rejected(db, trip, "ck_trips_dates_in_order")


def test_budget_needs_a_member_and_an_amount(db, trip, make_user):
    row = TripConstraint(trip_id=trip.id, type="budget", numeric_value=1000)
    assert_rejected(db, row, "ck_trip_constraints_budget_is_complete")

    row = TripConstraint(trip_id=trip.id, user_id=make_user("ravi").id, type="budget")
    assert_rejected(db, row, "ck_trip_constraints_budget_is_complete")


def test_member_has_one_budget_per_trip(db, trip, make_user):
    user = make_user("ravi")
    values = {"trip_id": trip.id, "user_id": user.id, "type": "budget", "numeric_value": 1000}
    db.add(TripConstraint(**values))
    db.commit()

    assert_rejected(db, TripConstraint(**values), "uq_trip_constraints_one_budget")


def test_deleting_a_trip_keeps_the_agents_memory(db, trip, make_user):
    memory = AgentMemory(
        agent_profile_id=make_user("ravi").agent_profile.id,
        source_trip_id=trip.id,
        content="Goa felt rushed",
        embedding=[0.0] * 768,
    )
    db.add(memory)
    db.commit()

    db.delete(trip)
    db.commit()
    db.refresh(memory)

    assert memory.source_trip_id is None
    assert memory.is_shared is False
