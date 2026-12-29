"""Saving, reading and combining member preferences."""

from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import GroupMember, MemberPreference, Trip
from app.models.preference import PreferenceCategory
from app.schemas.preference import PreferenceInput
from app.services.errors import NotFoundError


def save_preference(
    db: Session, user_id: int, data: PreferenceInput, trip_id: int | None = None
) -> None:
    """Add a preference, or update it if it exists. No trip_id means permanent."""
    if trip_id is not None:
        _require_trip_access(db, user_id, trip_id)
    statement = insert(MemberPreference).values(
        user_id=user_id, trip_id=trip_id, **data.model_dump()
    )
    db.execute(
        statement.on_conflict_do_update(
            constraint="uq_member_preferences_user_id_trip_id_category_value",
            set_={
                "sentiment": statement.excluded.sentiment,
                "weight": statement.excluded.weight,
                "is_hard": statement.excluded.is_hard,
            },
        )
    )
    db.commit()


def delete_preference(db: Session, user_id: int, preference_id: int) -> None:
    result = db.execute(
        delete(MemberPreference).where(
            MemberPreference.id == preference_id,
            MemberPreference.user_id == user_id,  # users can delete only their own
        )
    )
    if result.rowcount == 0:
        raise NotFoundError("Preference not found")
    db.commit()


def list_preferences(
    db: Session, user_id: int, trip_id: int | None = None
) -> list[MemberPreference]:
    """Permanent preferences, plus those of one trip when trip_id is given."""
    scope = MemberPreference.trip_id.is_(None)
    if trip_id is not None:
        scope = or_(scope, MemberPreference.trip_id == trip_id)
    query = select(MemberPreference).where(MemberPreference.user_id == user_id, scope)
    return list(db.scalars(query.order_by(MemberPreference.id)))


def effective_preferences(db: Session, user_id: int, trip_id: int) -> list[PreferenceInput]:
    """What applies to this trip. A trip-specific preference replaces the permanent one."""
    rows = list_preferences(db, user_id, trip_id)
    trip_keys = {override_key(row) for row in rows if row.trip_id is not None}
    return [
        PreferenceInput.model_validate(row)
        for row in rows
        if row.trip_id is not None or override_key(row) not in trip_keys
    ]


def override_key(row: MemberPreference | PreferenceInput) -> tuple[str, str]:
    """Preferences with the same key are about the same thing, so only one can apply."""
    # A trip has one pace, so "packed" for this trip replaces a permanent "relaxed".
    if row.category is PreferenceCategory.PACE:
        return (row.category, "")
    return (row.category, row.value)


def _require_trip_access(db: Session, user_id: int, trip_id: int) -> None:
    allowed = db.scalar(
        select(Trip.id)
        .join(GroupMember, GroupMember.group_id == Trip.group_id)
        .where(Trip.id == trip_id, GroupMember.user_id == user_id)
    )
    if allowed is None:
        raise NotFoundError("Trip not found")
