"""The data that flows through the LangGraph workflow."""

import operator
from typing import Annotated, TypedDict

from pydantic import BaseModel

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
