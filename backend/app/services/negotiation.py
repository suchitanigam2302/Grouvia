"""Prepares a group's data for the LangGraph workflow."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.llm import Embedder
from app.catalogue import Catalogue
from app.graph.state import AgentTask
from app.models import TripConstraint
from app.models.trip import ConstraintType
from app.services.errors import ConflictError
from app.services.groups import list_members
from app.services.memories import add_memories
from app.services.trips import build_member_context, get_trip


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
