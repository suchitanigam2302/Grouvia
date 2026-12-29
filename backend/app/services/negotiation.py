"""Prepares a group's data, runs the LangGraph negotiation and saves its progress."""

from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.agents.llm import UNAVAILABLE_MESSAGE, Embedder, LLMError, StructuredLLM
from app.algorithms.fairness import Priorities, priorities_from_history
from app.algorithms.group_rules import Members
from app.catalogue import Catalogue, without_activities
from app.graph.itinerary_graph import NoFeasibleItineraryError, create_itinerary
from app.graph.negotiation_graph import best_plans, stream_negotiation
from app.graph.state import AgentTask
from app.models import (
    AgentProposal,
    ItineraryApproval,
    ItineraryVersion,
    NegotiationRound,
    Trip,
    TripConstraint,
)
from app.models.itinerary import VersionStatus
from app.models.negotiation import RoundStatus
from app.models.trip import ConstraintType, TripStatus
from app.schemas.plan import Blocker, Conflict, RoundRecord, ScoredPlan
from app.services.approvals import apply_change_requests, rejected_activities
from app.services.errors import ConflictError, NotFoundError, ServiceError
from app.services.groups import list_members
from app.services.itineraries import save_itinerary
from app.services.memories import add_memories
from app.services.negotiation_recorder import NegotiationRecorder
from app.services.trips import build_member_context, get_trip

HISTORY_TRIPS = 3  # older trips no longer affect priorities


def prepare_agent_tasks(
    db: Session, embedder: Embedder, catalogue: Catalogue, trip_id: int, requester_id: int
) -> list[AgentTask]:
    """Build one separate task per group member, including their memories.

    This runs before the parallel part, because a database session is not safe to share
    between threads.
    """
    return [
        AgentTask(user_id=user_id, context=add_memories(db, embedder, catalogue, user_id, context))
        for user_id, context in load_members(db, trip_id, requester_id).items()
    ]


def load_members(db: Session, trip_id: int, requester_id: int) -> Members:
    """Read every member's budget and preferences for a trip. Memories are not included."""
    trip = get_trip(db, trip_id, requester_id)
    members = list_members(db, trip.group_id, requester_id)

    with_budget = set(
        db.scalars(
            select(TripConstraint.user_id).where(
                TripConstraint.trip_id == trip_id, TripConstraint.type == ConstraintType.BUDGET
            )
        )
    )
    missing = [m.user.name for m in members if m.user_id not in with_budget]
    if missing:
        raise ConflictError(f"These members still need to set a budget: {', '.join(missing)}")

    return {m.user_id: build_member_context(db, trip_id, m.user_id) for m in members}


def load_priorities(db: Session, group_id: int, user_ids: list[int]) -> Priorities:
    """Look at the group's latest finalized trips and favour members who lost out."""
    recent_trips = (
        select(Trip.id)
        .where(Trip.group_id == group_id, Trip.status == TripStatus.FINALIZED)
        .order_by(Trip.start_date.desc(), Trip.id.desc())
        .limit(HISTORY_TRIPS)
    )
    rows = db.execute(
        select(
            ItineraryVersion.trip_id,
            ItineraryApproval.user_id,
            ItineraryApproval.satisfaction_score,
        )
        .join(ItineraryVersion, ItineraryApproval.version_id == ItineraryVersion.id)
        .where(
            ItineraryVersion.trip_id.in_(recent_trips),
            ItineraryVersion.status == VersionStatus.APPROVED,
        )
    )
    past_trips: dict[int, dict[int, float]] = {}
    for trip_id, user_id, score in rows:
        past_trips.setdefault(trip_id, {})[user_id] = float(score)
    return priorities_from_history(user_ids, list(past_trips.values()))


class NegotiationResult(BaseModel):
    """plans holds the agreed plan, or the best alternatives when consensus is false."""

    consensus: bool
    plans: list[ScoredPlan]
    conflicts: list[Conflict]
    blockers: list[Blocker]  # filled only when no destination suits everyone
    version_id: int | None = None  # the itinerary, created only after consensus


def begin_negotiation(db: Session, trip_id: int, requester_id: int) -> None:
    """Check that the trip is ready and claim it. Fast, so an API request can wait for it."""
    load_members(db, trip_id, requester_id)  # fails if a budget is missing
    _claim_trip(db, trip_id)


def execute_negotiation(
    db: Session,
    llm: StructuredLLM,
    embedder: Embedder,
    catalogue: Catalogue,
    trip_id: int,
    requester_id: int,
    max_rounds: int,
    max_concurrency: int,
) -> NegotiationResult:
    """Negotiate a claimed trip. Slow, so the API runs it in the background.

    Consensus leads directly to an itinerary. Otherwise the group picks one of the plans with
    choose_alternative.
    """
    recorder = None
    try:
        recorder = NegotiationRecorder(db, trip_id)
        apply_change_requests(db, llm, trip_id)
        return _negotiate(
            db,
            llm,
            embedder,
            catalogue,
            trip_id,
            requester_id,
            max_rounds,
            max_concurrency,
            recorder,
        )
    except Exception as exc:
        # Never leave a trip stuck in "negotiating". The error itself is passed on.
        db.rollback()
        if recorder is not None:
            recorder.fail(_public_message(exc))
        _set_trip_status(db, trip_id, TripStatus.FAILED)
        raise


def run_negotiation(
    db: Session,
    llm: StructuredLLM,
    embedder: Embedder,
    catalogue: Catalogue,
    trip_id: int,
    requester_id: int,
    max_rounds: int,
    max_concurrency: int,
) -> NegotiationResult:
    """Begin and execute in one call."""
    begin_negotiation(db, trip_id, requester_id)
    return execute_negotiation(
        db, llm, embedder, catalogue, trip_id, requester_id, max_rounds, max_concurrency
    )


def recover_interrupted_negotiations(db: Session) -> int:
    """Mark negotiations as failed if the server stopped while they were running.

    Call this only at startup, when no negotiation can be running.
    """
    db.execute(
        update(NegotiationRound)
        .where(NegotiationRound.status == RoundStatus.IN_PROGRESS)
        .values(status=RoundStatus.FAILED, problem="The server restarted. Please try again.")
    )
    trips = db.execute(
        update(Trip).where(Trip.status == TripStatus.NEGOTIATING).values(status=TripStatus.FAILED)
    )
    db.commit()
    return trips.rowcount


def choose_alternative(
    db: Session,
    llm: StructuredLLM,
    catalogue: Catalogue,
    trip_id: int,
    requester_id: int,
    plan_index: int,
) -> ItineraryVersion:
    """Create the itinerary for one of the plans offered after a negotiation without consensus."""
    trip = get_trip(db, trip_id, requester_id)
    last_round = db.scalar(
        select(NegotiationRound)
        .where(NegotiationRound.trip_id == trip_id)
        .order_by(NegotiationRound.run_number.desc(), NegotiationRound.round_number.desc())
        .limit(1)
    )
    if last_round is None or last_round.status is not RoundStatus.NO_CONSENSUS:
        raise ConflictError("There are no alternatives to choose from")
    if not 0 <= plan_index < len(last_round.plans):
        raise NotFoundError("This alternative does not exist")

    # Budgets or preferences may have changed since the negotiation, so load them again.
    members = load_members(db, trip_id, requester_id)
    plan = ScoredPlan.model_validate(last_round.plans[plan_index])
    priorities = load_priorities(db, trip.group_id, list(members))
    avoid = _saved_objections(db, trip_id, last_round.run_number)
    allowed = without_activities(catalogue, rejected_activities(db, trip_id))
    group_budget, previous_status = trip.group_budget, trip.status
    _claim_trip(db, trip_id)
    try:
        itinerary = create_itinerary(llm, allowed, plan, members, group_budget, priorities, avoid)
        return save_itinerary(db, catalogue, trip_id, itinerary["plan"], itinerary["items"])
    except Exception:
        db.rollback()
        _set_trip_status(db, trip_id, previous_status)  # the group can pick another plan
        raise


def _saved_objections(db: Session, trip_id: int, run_number: int) -> set[str]:
    contents = db.scalars(
        select(AgentProposal.content)
        .join(NegotiationRound)
        .where(NegotiationRound.trip_id == trip_id, NegotiationRound.run_number == run_number)
    )
    return {i for content in contents for i in content.get("review", {}).get("objections", [])}


def _negotiate(
    db: Session,
    llm: StructuredLLM,
    embedder: Embedder,
    catalogue: Catalogue,
    trip_id: int,
    requester_id: int,
    max_rounds: int,
    max_concurrency: int,
    recorder: NegotiationRecorder,
) -> NegotiationResult:
    trip = get_trip(db, trip_id, requester_id)
    group_budget = trip.group_budget
    allowed = without_activities(catalogue, rejected_activities(db, trip_id))
    tasks = prepare_agent_tasks(db, embedder, allowed, trip_id, requester_id)
    members = {t.user_id: t.context for t in tasks}
    priorities = load_priorities(db, trip.group_id, list(members))
    db.commit()  # do not keep a transaction open during the slow LLM calls

    conflicts: list[Conflict] = []
    blockers: list[Blocker] = []
    records: list[RoundRecord] = []
    steps = stream_negotiation(
        llm, allowed, tasks, group_budget, priorities, max_rounds, max_concurrency
    )
    for step, changes in steps:
        recorder.record(step, changes)
        if step == "find_options":
            conflicts, blockers = changes["conflicts"], changes["blockers"]
        elif step == "close_round":
            records += changes["rounds"]

    plans = best_plans(records)
    consensus = bool(records) and records[-1].consensus
    version_id = None
    if consensus:
        objections = {i for record in records for r in record.reviews for i in r.objections}
        itinerary = create_itinerary(
            llm, allowed, plans[0], members, group_budget, priorities, objections
        )
        # This also changes the trip's status to "awaiting approval".
        version_id = save_itinerary(
            db, catalogue, trip_id, itinerary["plan"], itinerary["items"]
        ).id
    else:
        recorder.finish_without_consensus(plans, blockers)
        _set_trip_status(db, trip_id, TripStatus.PLANNING if plans else TripStatus.FAILED)
    return NegotiationResult(
        consensus=consensus,
        version_id=version_id,
        plans=plans,
        conflicts=conflicts,
        blockers=blockers,
    )


def _public_message(exc: Exception) -> str:
    """Explain a failure to users without revealing internal details."""
    if isinstance(exc, LLMError):
        return UNAVAILABLE_MESSAGE
    if isinstance(exc, (ServiceError, NoFeasibleItineraryError)):
        return str(exc)
    return "Something went wrong. Please try again."


def _claim_trip(db: Session, trip_id: int) -> None:
    """Mark the trip as negotiating in one step, so two runs cannot start together."""
    claimed = db.execute(
        update(Trip)
        .where(
            Trip.id == trip_id,
            Trip.status.not_in([TripStatus.NEGOTIATING, TripStatus.FINALIZED]),
        )
        .values(status=TripStatus.NEGOTIATING)
    )
    db.commit()
    if claimed.rowcount == 0:
        raise ConflictError("This trip is already being negotiated or is finalized")


def _set_trip_status(db: Session, trip_id: int, status: TripStatus) -> None:
    db.execute(update(Trip).where(Trip.id == trip_id).values(status=status))
    db.commit()
