"""The structured message a personal agent sends to the group."""

from decimal import Decimal

from pydantic import BaseModel, Field


class ActivityChoice(BaseModel):
    activity_id: str
    reason: str = Field(description="One short sentence")
    flexible: bool = Field(description="True if the member could give this up in negotiation")


class DestinationChoice(BaseModel):
    destination_id: str
    reason: str = Field(description="One short sentence")
    activities: list[ActivityChoice] = Field(min_length=1, max_length=12)


class MemoryConflict(BaseModel):
    """Activities that resemble something the member had a bad experience with."""

    memory: str = Field(description="The memory, copied from the member data")
    activity_ids: list[str] = Field(description="Every similar activity, in any destination")


class ProposalDraft(BaseModel):
    """What the LLM writes. It contains no prices or scores: Python calculates those."""

    # First on purpose: the LLM writes fields in order, so it thinks about conflicts
    # before it chooses. Python then checks that the choices respect this list.
    memory_conflicts: list[MemoryConflict] = Field(default=[], max_length=10)
    choices: list[DestinationChoice] = Field(
        min_length=1, max_length=3, description="Best choice first"
    )


class PricedChoice(DestinationChoice):
    estimated_cost: Decimal


class PersonalProposal(BaseModel):
    """A checked proposal, ready to share with the group."""

    choices: list[PricedChoice]
    # Hard constraints that Python cannot check, so a person must.
    unverified_constraints: list[str]
