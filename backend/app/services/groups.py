"""Group creation and membership."""

from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models import (
    Group,
    GroupMember,
    GroupRole,
    ItineraryApproval,
    ItineraryVersion,
    MemberPreference,
    Trip,
    TripConstraint,
    User,
)
from app.models.itinerary import ApprovalStatus, VersionStatus
from app.models.trip import TripStatus
from app.schemas.group import GroupCreate, GroupMemberAdd
from app.services.errors import ConflictError, NotFoundError, PermissionDeniedError


def create_group(db: Session, owner_id: int, data: GroupCreate) -> Group:
    """Create a group and add its creator as the owner."""
    if db.get(User, owner_id) is None:
        raise NotFoundError("User not found")
    group = Group(
        name=data.name,
        created_by=owner_id,
        members=[GroupMember(user_id=owner_id, role=GroupRole.OWNER)],
    )
    db.add(group)
    db.commit()
    return group


def add_member(db: Session, group_id: int, requester_id: int, data: GroupMemberAdd) -> GroupMember:
    """Add a registered user to a group. Only the group owner may do this."""
    if require_membership(db, group_id, requester_id).role is not GroupRole.OWNER:
        raise PermissionDeniedError("Only the group owner can add members")

    user = db.scalar(select(User).where(User.email == data.email))
    if user is None:
        raise NotFoundError("No registered user has this email")

    member = GroupMember(group_id=group_id, user_id=user.id, role=GroupRole.MEMBER)
    db.add(member)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if exc.orig.diag.constraint_name == "uq_group_members_group_id_user_id":
            raise ConflictError("This user is already in the group") from exc
        raise
    return member


def remove_member(db: Session, group_id: int, requester_id: int, user_id: int) -> None:
    """Leave a group, or remove somebody as its owner.

    Without this, one member who never answers could block every trip of the group.
    """
    requester = require_membership(db, group_id, requester_id)
    if requester_id != user_id and requester.role is not GroupRole.OWNER:
        raise PermissionDeniedError("Only the group owner can remove members")
    # Locks: nobody can approve a trip or start a negotiation until this is finished.
    db.get(Group, group_id, with_for_update=True)
    trips = db.scalars(
        select(Trip)
        .where(Trip.group_id == group_id)
        .order_by(Trip.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    members = list_members(db, group_id, requester_id)
    leaving = next((m for m in members if m.user_id == user_id), None)
    if leaving is None:
        raise NotFoundError("This user is not in the group")
    if any(trip.status is TripStatus.NEGOTIATING for trip in trips):
        raise ConflictError("The agents are negotiating a trip. Wait until they have finished.")

    remaining = [m for m in members if m is not leaving]
    if not remaining:
        db.execute(delete(Group).where(Group.id == group_id))  # its trips go with it
        db.commit()
        return
    if leaving.role is GroupRole.OWNER:
        remaining[0].role = GroupRole.OWNER  # the member who joined first
    db.delete(leaving)
    for trip in trips:
        if trip.status is not TripStatus.FINALIZED:  # a final trip stays as it was agreed
            _withdraw(db, trip, user_id)
    db.commit()


def _withdraw(db: Session, trip: Trip, user_id: int) -> None:
    """Remove a member's part of an open trip, and finish the approval if only they were missing."""
    for table in (TripConstraint, MemberPreference):
        db.execute(delete(table).where(table.trip_id == trip.id, table.user_id == user_id))
    version = db.scalars(
        select(ItineraryVersion).where(
            ItineraryVersion.trip_id == trip.id, ItineraryVersion.status == VersionStatus.PROPOSED
        )
    ).one_or_none()
    if version is None:
        return
    approvals = db.scalars(
        select(ItineraryApproval).where(ItineraryApproval.version_id == version.id)
    ).all()
    others = [a for a in approvals if a.user_id != user_id]
    if len(others) == len(approvals):
        return  # joined after this itinerary was created
    if not others:
        version.status = VersionStatus.SUPERSEDED
        if trip.status is TripStatus.AWAITING_APPROVAL:
            trip.status = TripStatus.PLANNING
        return
    # The total is a price per person times the number of people.
    version.total_cost = version.total_cost / len(approvals) * Decimal(len(others))
    db.execute(
        delete(ItineraryApproval).where(
            ItineraryApproval.version_id == version.id, ItineraryApproval.user_id == user_id
        )
    )
    everyone_approved = all(a.status is ApprovalStatus.APPROVED for a in others)
    if everyone_approved and trip.status is TripStatus.AWAITING_APPROVAL:
        version.status, trip.status = VersionStatus.APPROVED, TripStatus.FINALIZED


def list_members(db: Session, group_id: int, requester_id: int) -> list[GroupMember]:
    """List a group's members. Only members may see the list."""
    require_membership(db, group_id, requester_id)
    query = (
        select(GroupMember)
        .where(GroupMember.group_id == group_id)
        .options(joinedload(GroupMember.user))  # one query instead of one per member
        .order_by(GroupMember.id)
    )
    return list(db.scalars(query))


def list_groups(db: Session, user_id: int) -> list[Group]:
    """List the groups a user belongs to."""
    query = select(Group).join(GroupMember).where(GroupMember.user_id == user_id).order_by(Group.id)
    return list(db.scalars(query))


def require_membership(db: Session, group_id: int, user_id: int) -> GroupMember:
    """Return the user's membership, or fail if they are not in the group."""
    membership = db.scalar(
        select(GroupMember).where(GroupMember.group_id == group_id, GroupMember.user_id == user_id)
    )
    if membership is None:
        # Same answer for "does not exist" and "not yours", so outsiders learn nothing.
        raise NotFoundError("Group not found")
    return membership
