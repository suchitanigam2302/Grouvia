"""Trips, individual budgets, and the data handed to a personal agent."""

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Trip, TripConstraint
from app.models.trip import ConstraintType
from app.schemas.trip import BudgetInput, MemberContext, TripCreate
from app.services.errors import ConflictError, NotFoundError
from app.services.groups import require_membership
from app.services.preferences import effective_preferences


def create_trip(db: Session, group_id: int, requester_id: int, data: TripCreate) -> Trip:
    require_membership(db, group_id, requester_id)
    trip = Trip(group_id=group_id, **data.model_dump())
    db.add(trip)
    db.commit()
    return trip


def get_trip(db: Session, trip_id: int, requester_id: int) -> Trip:
    """Return a trip only if the requester belongs to its group."""
    trip = db.get(Trip, trip_id)
    if trip is None:
        raise NotFoundError("Trip not found")
    try:
        require_membership(db, trip.group_id, requester_id)
    except NotFoundError as exc:
        raise NotFoundError("Trip not found") from exc
    return trip


def set_budget(db: Session, trip_id: int, user_id: int, data: BudgetInput) -> None:
    """Save a member's total budget for a trip, replacing any earlier amount."""
    get_trip(db, trip_id, user_id)
    statement = insert(TripConstraint).values(
        trip_id=trip_id, user_id=user_id, type=ConstraintType.BUDGET, numeric_value=data.amount
    )
    db.execute(
        statement.on_conflict_do_update(
            index_elements=["trip_id", "user_id"],
            index_where=text("type = 'budget'"),
            set_={"numeric_value": statement.excluded.numeric_value},
        )
    )
    db.commit()


def build_member_context(db: Session, trip_id: int, user_id: int) -> MemberContext:
    """Collect one member's data for their agent. Never includes another member's data."""
    trip = get_trip(db, trip_id, user_id)
    budget = db.scalar(
        select(TripConstraint.numeric_value).where(
            TripConstraint.trip_id == trip_id,
            TripConstraint.user_id == user_id,
            TripConstraint.type == ConstraintType.BUDGET,
        )
    )
    if budget is None:
        raise ConflictError("Set a budget for this trip first")
    return MemberContext(
        start_date=trip.start_date,
        end_date=trip.end_date,
        budget=budget,
        preferences=effective_preferences(db, user_id, trip_id),
    )
