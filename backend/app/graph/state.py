"""The data that flows through the LangGraph workflow."""

import operator
from decimal import Decimal
from typing import Annotated, TypedDict

from pydantic import BaseModel

from app.algorithms.fairness import Priorities
from app.catalogue import Destination
from app.schemas.plan import (
    Blocker,
    Conflict,
    MemberReview,
    RoundRecord,
    ScoredPlan,
    SharedProposal,
)
from app.schemas.proposal import PersonalProposal
from app.schemas.trip import MemberContext


class AgentTask(BaseModel):
    """All that one personal agent receives: its own member's data and nothing else."""

    user_id: int
    context: MemberContext


class AgentResult(BaseModel):
    """One agent's outcome. Exactly one of proposal and problem is set."""

    user_id: int
    proposal: PersonalProposal | None = None
    problem: str | None = None


class ProposalState(TypedDict):
    tasks: list[AgentTask]
    # Parallel agents all write here. The reducer (operator.add) joins their lists.
    # Without it, LangGraph raises an error instead of choosing whose write survives.
    results: Annotated[list[AgentResult], operator.add]


class ReviewTask(BaseModel):
    """What one personal agent receives when it reviews a plan."""

    task: AgentTask
    plans: list[ScoredPlan]
    destinations: list[Destination]  # one for each plan
    proposals: list[SharedProposal]
    round_number: int


class NegotiationState(TypedDict, total=False):
    # Input
    tasks: list[AgentTask]
    group_budget: Decimal | None
    max_rounds: int
    priorities: Priorities
    # Calculated once
    options: list[Destination]
    conflicts: list[Conflict]
    blockers: list[Blocker]
    # Changes every round
    round_number: int
    suggestions: list[ScoredPlan]
    plans: list[ScoredPlan]
    # Written by parallel agents or added to in every round
    proposals: Annotated[list[SharedProposal], operator.add]
    reviews: Annotated[list[MemberReview], operator.add]
    rounds: Annotated[list[RoundRecord], operator.add]
