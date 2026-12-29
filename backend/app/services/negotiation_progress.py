"""Reads a saved negotiation for display."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AgentProfile, AgentProposal, NegotiationRound
from app.schemas.views import AgentView, NegotiationView, RoundView
from app.services.trips import get_trip


def get_progress(db: Session, trip_id: int, requester_id: int) -> NegotiationView:
    """The latest run, round by round. It can be read while the negotiation is running."""
    trip = get_trip(db, trip_id, requester_id)
    rounds = db.scalars(
        select(NegotiationRound)
        .where(NegotiationRound.trip_id == trip_id)
        .order_by(NegotiationRound.run_number.desc(), NegotiationRound.round_number)
    ).all()
    latest = [r for r in rounds if r.run_number == rounds[0].run_number]

    agents: dict[int, list[AgentView]] = {r.id: [] for r in latest}
    messages = db.execute(
        select(AgentProposal.round_id, AgentProfile.user_id, AgentProposal.content)
        .join(AgentProfile)
        .where(AgentProposal.round_id.in_(agents))
        .order_by(AgentProfile.user_id)
    )
    for round_id, user_id, content in messages:
        agents[round_id].append(AgentView(user_id=user_id, **content))
    return NegotiationView(
        trip_status=trip.status,
        run_number=latest[0].run_number if latest else None,
        rounds=[
            RoundView.model_validate({**_columns(row), "agents": agents[row.id]}) for row in latest
        ],
    )


def _columns(row: NegotiationRound) -> dict:
    names = ("round_number", "status", "conflicts", "plans", "blockers", "problem", "group_score")
    return {name: getattr(row, name) for name in names}
