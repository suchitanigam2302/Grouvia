"""Members approve an itinerary or ask for changes."""

from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.llm import StructuredLLM
from app.agents.preference_analyzer import analyze_preferences
from app.models import ItineraryApproval, ItineraryItem, ItineraryVersion, Trip
from app.models.itinerary import ApprovalStatus, VersionStatus
from app.models.trip import TripStatus
from app.schemas.approval import ApprovalInput
from app.schemas.preference import PreferenceInput
from app.services.errors import ConflictError, NotFoundError
from app.services.preferences import effective_preferences, override_key, save_preference
from app.services.trips import get_trip

MAX_WEIGHT = 5


class ApprovalOutcome(StrEnum):
    WAITING = "waiting"  # someone has not answered yet
    CHANGES_NEEDED = "changes_needed"  # everyone answered, and someone wants changes
    FINALIZED = "finalized"


def decide(db: Session, trip_id: int, user_id: int, data: ApprovalInput) -> ApprovalOutcome:
    """Save one member's decision. The trip is final only when everyone has approved."""
    get_trip(db, trip_id, user_id)
    # Lock the trip until commit. Without this, two members who answer at the same moment
    # could each see the other as "pending", and the trip would never be finalized.
    trip = db.scalar(
        select(Trip)
        .where(Trip.id == trip_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    version = db.get(ItineraryVersion, data.version_id)
    if version is None or version.trip_id != trip_id:
        raise NotFoundError("Itinerary not found")
    if trip.status != TripStatus.AWAITING_APPROVAL or version.status != VersionStatus.PROPOSED:
        raise ConflictError("This itinerary is not waiting for approval. Please reload the page")

    approvals = db.scalars(
        select(ItineraryApproval).where(ItineraryApproval.version_id == version.id)
    ).all()
    own = next((a for a in approvals if a.user_id == user_id), None)
    if own is None:
        raise ConflictError("You joined after this itinerary was created")
    planned = set(
        db.scalars(select(ItineraryItem.activity_id).where(ItineraryItem.version_id == version.id))
    )
    if not set(data.rejected_activities) <= planned:
        raise NotFoundError("A rejected activity is not part of this itinerary")

    own.status = ApprovalStatus.APPROVED if data.approved else ApprovalStatus.CHANGES_REQUESTED
    own.feedback = data.feedback
    own.rejected_activities = sorted(set(data.rejected_activities))

    statuses = {a.status for a in approvals}
    if statuses == {ApprovalStatus.APPROVED}:
        version.status = VersionStatus.APPROVED
        trip.status = TripStatus.FINALIZED
        outcome = ApprovalOutcome.FINALIZED
    elif ApprovalStatus.PENDING in statuses:
        outcome = ApprovalOutcome.WAITING
    else:
        outcome = ApprovalOutcome.CHANGES_NEEDED
    db.commit()
    return outcome


def rejected_activities(db: Session, trip_id: int) -> set[str]:
    """Everything members rejected in any version, so a new plan cannot bring it back."""
    rows = db.scalars(
        select(ItineraryApproval.rejected_activities)
        .join(ItineraryVersion)
        .where(
            ItineraryVersion.trip_id == trip_id,
            ItineraryApproval.status == ApprovalStatus.CHANGES_REQUESTED,
        )
    )
    return {activity_id for row in rows for activity_id in row}


def apply_change_requests(db: Session, llm: StructuredLLM, trip_id: int) -> None:
    """Turn written feedback on the latest itinerary into preferences for this trip only.

    This way feedback changes the scores, instead of being a hint that an LLM may ignore.
    Members can see and edit these preferences like any others.
    """
    version = db.scalar(
        select(ItineraryVersion)
        .where(
            ItineraryVersion.trip_id == trip_id, ItineraryVersion.status == VersionStatus.PROPOSED
        )
        .order_by(ItineraryVersion.version_number.desc())
        .limit(1)
    )
    if version is None:
        return
    requests = db.execute(
        select(ItineraryApproval.user_id, ItineraryApproval.feedback).where(
            ItineraryApproval.version_id == version.id,
            ItineraryApproval.status == ApprovalStatus.CHANGES_REQUESTED,
            ItineraryApproval.feedback.is_not(None),
        )
    ).all()
    # Ask the LLM about everyone before saving anything, so a failure changes nothing.
    wishes = [(user_id, analyze_preferences(llm, feedback)) for user_id, feedback in requests]
    for user_id, found in wishes:
        current = {override_key(p): p for p in effective_preferences(db, user_id, trip_id)}
        for request in found:
            stronger = _strengthen(current.get(override_key(request)), request)
            if stronger is not None:
                save_preference(db, user_id, stronger, trip_id)
    # Done with this version. Otherwise every retry would raise the same weights again.
    version.status = VersionStatus.SUPERSEDED
    db.commit()


def _strengthen(
    current: PreferenceInput | None, request: PreferenceInput
) -> PreferenceInput | None:
    """What to save when feedback mentions something the member already has a preference about.

    "More nature" from a nature lover must count for more than before. A must, such as a diet,
    is never weakened here: the text was read by an LLM and nobody confirmed the result.
    """
    if current is None:
        return request
    if (current.value, current.sentiment) != (request.value, request.sentiment):
        return None if current.is_hard else request
    weight = min(MAX_WEIGHT, max(request.weight, current.weight + 1))
    return request.model_copy(
        update={"weight": weight, "is_hard": current.is_hard or request.is_hard}
    )
