"""Saving and reading itinerary versions."""

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.catalogue import Catalogue
from app.models import ItineraryApproval, ItineraryItem, ItineraryVersion, Trip
from app.models.itinerary import VersionStatus
from app.models.trip import TripStatus
from app.schemas.itinerary import ScheduledItem
from app.schemas.plan import ScoredPlan
from app.schemas.views import ApprovalView, ItineraryItemView, ItineraryView
from app.services.errors import ConflictError, NotFoundError
from app.services.trips import get_trip


def save_itinerary(
    db: Session,
    catalogue: Catalogue,
    trip_id: int,
    plan: ScoredPlan,
    items: list[ScheduledItem],
) -> ItineraryVersion:
    """Save a new version and ask every member for approval, all in one transaction."""
    # An older proposal can no longer be approved. Its rows stay as history.
    db.execute(
        update(ItineraryVersion)
        .where(
            ItineraryVersion.trip_id == trip_id, ItineraryVersion.status == VersionStatus.PROPOSED
        )
        .values(status=VersionStatus.SUPERSEDED)
    )
    latest = db.scalar(
        select(func.max(ItineraryVersion.version_number)).where(ItineraryVersion.trip_id == trip_id)
    )
    version = ItineraryVersion(
        trip_id=trip_id,
        version_number=(latest or 0) + 1,
        group_score=plan.group_score,
        total_cost=plan.cost_per_person * len(plan.member_scores),
    )
    db.add(version)
    db.flush()  # gives the version its ID

    costs = {a.id: a.cost for d in catalogue.destinations for a in d.activities}
    db.add_all(
        ItineraryItem(
            version_id=version.id, estimated_cost=costs[item.activity_id], **item.model_dump()
        )
        for item in items
    )
    db.add_all(
        ItineraryApproval(
            version_id=version.id, user_id=s.user_id, satisfaction_score=s.satisfaction
        )
        for s in plan.member_scores
    )
    db.execute(update(Trip).where(Trip.id == trip_id).values(status=TripStatus.AWAITING_APPROVAL))
    db.commit()
    return version


def get_latest_itinerary(
    db: Session, trip_id: int, requester_id: int
) -> tuple[ItineraryVersion, list[ItineraryItem]]:
    get_trip(db, trip_id, requester_id)
    version = db.scalar(
        select(ItineraryVersion)
        .where(ItineraryVersion.trip_id == trip_id)
        .order_by(ItineraryVersion.version_number.desc())
        .limit(1)
    )
    if version is None:
        raise NotFoundError("This trip has no itinerary yet")
    items = db.scalars(
        select(ItineraryItem)
        .where(ItineraryItem.version_id == version.id)
        .order_by(ItineraryItem.day_number, ItineraryItem.start_time)
    )
    return version, list(items)


def get_itinerary_view(db: Session, trip_id: int, requester_id: int) -> ItineraryView:
    version, items = get_latest_itinerary(db, trip_id, requester_id)
    approvals = db.scalars(
        select(ItineraryApproval)
        .where(ItineraryApproval.version_id == version.id)
        .order_by(ItineraryApproval.user_id)
    )
    return ItineraryView(
        version_id=version.id,
        version_number=version.version_number,
        status=version.status,
        group_score=version.group_score,
        total_cost=version.total_cost,
        items=[ItineraryItemView.model_validate(i) for i in items],
        approvals=[ApprovalView.model_validate(a) for a in approvals],
    )


def finalized_destination(
    db: Session, catalogue: Catalogue, trip_id: int, requester_id: int
) -> str:
    """The name of the place a finalized trip goes to."""
    if get_trip(db, trip_id, requester_id).status != TripStatus.FINALIZED:
        raise ConflictError("Give feedback after the trip has been finalized")
    _, items = get_latest_itinerary(db, trip_id, requester_id)
    return next(
        d.name
        for d in catalogue.destinations
        if any(a.id == items[0].activity_id for a in d.activities)
    )
