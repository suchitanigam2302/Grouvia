"""Saves a negotiation while it runs, so that members can follow its progress."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AgentProfile, AgentProposal, NegotiationRound
from app.models.negotiation import RoundStatus
from app.schemas.plan import Blocker, ScoredPlan


class NegotiationRecorder:
    """Writes one run: a row per round, and a row per agent inside each round."""

    def __init__(self, db: Session, trip_id: int) -> None:
        self._db = db
        self._trip_id = trip_id
        last_run = db.scalar(
            select(func.max(NegotiationRound.run_number)).where(NegotiationRound.trip_id == trip_id)
        )
        self._run_number = (last_run or 0) + 1
        self._conflicts: list[dict[str, Any]] = []
        self._open_round(1)

    def record(self, step: str, changes: dict[str, Any]) -> None:
        """Save what one graph step changed."""
        if step == "find_options":
            self._conflicts = [c.model_dump() for c in changes["conflicts"]]
            self._round.conflicts = self._conflicts
        elif step == "propose":
            for proposal in changes["proposals"]:
                self._save_message(proposal.user_id, "proposal", proposal)
        elif step == "negotiate":
            if changes["round_number"] > 1:  # round 1 is already open
                self._open_round(changes["round_number"])
            self._save_plans(changes["plans"])
        elif step == "review":
            for review in changes["reviews"]:
                self._save_message(review.user_id, "review", review)
        elif step == "close_round":
            consensus = changes["rounds"][0].consensus
            self._round.status = RoundStatus.CONSENSUS if consensus else RoundStatus.NO_CONSENSUS
        self._db.commit()

    def finish_without_consensus(self, plans: list[ScoredPlan], blockers: list[Blocker]) -> None:
        """Keep the final ranking in the last round. Members choose from this list."""
        self._round.status = RoundStatus.NO_CONSENSUS
        self._save_plans(plans)
        if not plans:
            self._round.blockers = [b.model_dump() for b in blockers]
            self._round.problem = "No destination suits everyone's limits."
        self._db.commit()

    def fail(self, message: str) -> None:
        self._round.status = RoundStatus.FAILED
        self._round.problem = message
        self._db.commit()

    def _open_round(self, round_number: int) -> None:
        self._round = NegotiationRound(
            trip_id=self._trip_id,
            run_number=self._run_number,
            round_number=round_number,
            conflicts=self._conflicts,
        )
        self._messages: dict[int, AgentProposal] = {}
        self._db.add(self._round)
        self._db.commit()

    def _save_plans(self, plans: list[ScoredPlan]) -> None:
        self._round.plans = [p.model_dump(mode="json") for p in plans]
        self._round.group_score = plans[0].group_score if plans else None

    def _save_message(self, user_id: int, kind: str, message: Any) -> None:
        row = self._messages.get(user_id)
        if row is None:
            profile_id = self._db.scalar(
                select(AgentProfile.id).where(AgentProfile.user_id == user_id)
            )
            row = AgentProposal(round_id=self._round.id, agent_profile_id=profile_id, content={})
            self._db.add(row)
            self._messages[user_id] = row
        # A new dict, because SQLAlchemy does not notice changes inside an existing one.
        row.content = {**row.content, kind: message.model_dump(mode="json")}
