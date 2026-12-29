"""Prepares a group's data, runs the LangGraph negotiation and saves its progress."""

from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.agents.llm import Embedder, StructuredLLM
from app.algorithms.fairness import Priorities, priorities_from_history
from app.catalogue import Catalogue
from app.graph.negotiation_graph import best_plans, stream_negotiation
from app.graph.state import AgentTask
from app.models import (
    AgentProfile,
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
from app.schemas.plan import Blocker, Conflict, RoundRecord, ScoredPlan, SharedProposal
from app.services.errors import ConflictError
from app.services.groups import list_members
from app.services.memories import add_memories
from app.services.trips import build_member_context, get_trip

HISTORY_TRIPS = 3  # older trips no longer affect priorities


def prepare_agent_tasks(
    db: Session, embedder: Embedder, catalogue: Catalogue, trip_id: int, requester_id: int
) -> list[AgentTask]:
    """Build one separate task per group member.

    This runs before the parallel part, because a database session is not safe to share
    between threads.
    """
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

    tasks = []
    for member in members:
        context = build_member_context(db, trip_id, member.user_id)
        context = add_memories(db, embedder, catalogue, member.user_id, context)
        tasks.append(AgentTask(user_id=member.user_id, context=context))
    return tasks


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
    """Negotiate one trip and save every round as soon as it ends."""
    tasks = prepare_agent_tasks(db, embedder, catalogue, trip_id, requester_id)
    trip = get_trip(db, trip_id, requester_id)
    group_budget = trip.group_budget
    priorities = load_priorities(db, trip.group_id, [t.user_id for t in tasks])
    _claim_trip(db, trip_id)
    try:
        return _run_and_save(
            db,
            llm,
            catalogue,
            trip_id,
            tasks,
            group_budget,
            priorities,
            max_rounds,
            max_concurrency,
        )
    except Exception:
        # Never leave a trip stuck in "negotiating". The error itself is passed on.
        db.rollback()
        db.execute(
            update(NegotiationRound)
            .where(
                NegotiationRound.trip_id == trip_id,
                NegotiationRound.status == RoundStatus.IN_PROGRESS,
            )
            .values(status=RoundStatus.FAILED)
        )
        _set_trip_status(db, trip_id, TripStatus.FAILED)
        raise


def _run_and_save(
    db: Session,
    llm: StructuredLLM,
    catalogue: Catalogue,
    trip_id: int,
    tasks: list[AgentTask],
    group_budget: Decimal | None,
    priorities: Priorities,
    max_rounds: int,
    max_concurrency: int,
) -> NegotiationResult:
    last_run = db.scalar(
        select(func.max(NegotiationRound.run_number)).where(NegotiationRound.trip_id == trip_id)
    )
    run_number = (last_run or 0) + 1
    profiles = dict(
        db.execute(
            select(AgentProfile.user_id, AgentProfile.id).where(
                AgentProfile.user_id.in_([t.user_id for t in tasks])
            )
        ).all()
    )

    conflicts: list[Conflict] = []
    blockers: list[Blocker] = []
    proposals: dict[int, SharedProposal] = {}
    records: list[RoundRecord] = []
    row = _open_round(db, trip_id, run_number, 1)

    steps = stream_negotiation(
        llm, catalogue, tasks, group_budget, priorities, max_rounds, max_concurrency
    )
    for step, changes in steps:
        if step == "find_options":
            conflicts, blockers = changes["conflicts"], changes["blockers"]
            row.conflicts = [c.model_dump() for c in conflicts]
            db.commit()
        elif step == "propose":
            proposals |= {p.user_id: p for p in changes["proposals"]}
        elif step == "negotiate" and records:  # round 1 already has a row
            row = _open_round(db, trip_id, run_number, changes["round_number"], conflicts)
        elif step == "close_round":
            record = changes["rounds"][0]
            _save_round(db, row, record, proposals if not records else {}, profiles)
            records.append(record)

    if not records:  # no destination suits everyone's hard constraints
        row.status = RoundStatus.NO_CONSENSUS
    plans = best_plans(records)
    # Phase 8 will create the itinerary here and ask for approval.
    _set_trip_status(db, trip_id, TripStatus.PLANNING if plans else TripStatus.FAILED)
    return NegotiationResult(
        consensus=bool(records) and records[-1].consensus,
        plans=plans,
        conflicts=conflicts,
        blockers=blockers,
    )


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


def _open_round(
    db: Session,
    trip_id: int,
    run_number: int,
    round_number: int,
    conflicts: list[Conflict] | None = None,
) -> NegotiationRound:
    row = NegotiationRound(
        trip_id=trip_id,
        run_number=run_number,
        round_number=round_number,
        conflicts=[c.model_dump() for c in conflicts or []],
    )
    db.add(row)
    db.commit()
    return row


def _save_round(
    db: Session,
    row: NegotiationRound,
    record: RoundRecord,
    proposals: dict[int, SharedProposal],
    profiles: dict[int, int],
) -> None:
    """Save the plans, plus each agent's proposal (round 1) and review."""
    row.status = RoundStatus.CONSENSUS if record.consensus else RoundStatus.NO_CONSENSUS
    row.plans = [p.model_dump(mode="json") for p in record.plans]
    row.group_score = record.plans[0].group_score if record.plans else None
    reviews = {r.user_id: r for r in record.reviews}
    for user_id, profile_id in profiles.items():
        content = {}
        if user_id in proposals:
            content["proposal"] = proposals[user_id].model_dump(mode="json")
        if user_id in reviews:
            content["review"] = reviews[user_id].model_dump(mode="json")
        if content:
            db.add(AgentProposal(round_id=row.id, agent_profile_id=profile_id, content=content))
    db.commit()
