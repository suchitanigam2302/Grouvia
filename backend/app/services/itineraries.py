"""Saving and reading itinerary versions."""

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.catalogue import Catalogue
from app.models import ItineraryApproval, ItineraryItem, ItineraryVersion, Trip
from app.models.itinerary import VersionStatus
from app.models.trip import TripStatus
from app.schemas.itinerary import ScheduledItem
from app.schemas.plan import ScoredPlan
from app.services.errors import NotFoundError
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
