"""Messages used during negotiation.

Anything marked "shared" can be seen by the whole group. Shared messages carry IDs and flags,
never an agent's free text, because its reasons may reveal private memories.
"""

from decimal import Decimal

from pydantic import BaseModel, Field


class PlanDraft(BaseModel):
    """One plan for the whole group, as written by the Group Negotiator."""

    destination_id: str
    activity_ids: list[str] = Field(min_length=1, max_length=15)
    compromise: str = Field(description="One sentence on how this balances the members")


class PlanDrafts(BaseModel):
    plans: list[PlanDraft] = Field(min_length=1, max_length=3)


class MemberScore(BaseModel):
    user_id: int
    satisfaction: float
    parts: dict[str, float]  # how each part of the formula scored, from 0 to 1


class ScoredPlan(PlanDraft):
    """A valid plan with numbers calculated by Python."""

    cost_per_person: Decimal
    member_scores: list[MemberScore]
    group_score: float
    fairness: float  # 1 = everyone equally satisfied
    selection_score: float  # group score after priorities, used only for ranking


class SharedActivity(BaseModel):
    activity_id: str
    flexible: bool


class SharedChoice(BaseModel):
    destination_id: str
    activities: list[SharedActivity]


class SharedProposal(BaseModel):
    """Shared: a personal proposal without its reasons."""

    user_id: int
    choices: list[SharedChoice] = []
    problem: str | None = None


class MemoryObjection(BaseModel):
    memory: str = Field(description="The bad experience, copied exactly from the member data")
    activity_id: str = Field(description="The activity in a plan that resembles it")


class ReviewDraft(BaseModel):
    """Private: what a personal agent writes about a plan."""

    objections: list[MemoryObjection] = Field(max_length=10)
    requests: list[str] = Field(max_length=3, description="Activity IDs the member wants added")
    gives_up: list[str] = Field(
        max_length=5, description="Activity IDs the member wanted but can give up"
    )


class MemberReview(BaseModel):
    """Shared: a checked review. It does not say which memory caused an objection."""

    user_id: int
    round_number: int
    objections: list[str] = []
    requests: list[str] = []
    gives_up: list[str] = []
    problem: str | None = None


class Conflict(BaseModel):
    """Two sides who want opposite things."""

    category: str
    value: str
    wanted_by: list[int]
    unwanted_by: list[int]


class Blocker(BaseModel):
    """One limit that leaves the group without options. user_id is None for the group budget."""

    user_id: int | None
    limit: str


class RoundRecord(BaseModel):
    """Shared: everything that happened in one round. The first plan is the main one."""

    round_number: int
    plans: list[ScoredPlan]
    reviews: list[MemberReview]
    consensus: bool
