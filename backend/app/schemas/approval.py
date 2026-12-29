from typing import Annotated, Self

from pydantic import BaseModel, StringConstraints, model_validator

Feedback = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class ApprovalInput(BaseModel):
    version_id: int  # proves which itinerary the member was looking at
    approved: bool
    feedback: Feedback | None = None
    rejected_activities: list[str] = []

    @model_validator(mode="after")
    def decision_is_clear(self) -> Self:
        wants_changes = self.feedback is not None or bool(self.rejected_activities)
        if self.approved and wants_changes:
            raise ValueError("Approve without changes, or request changes without approving")
        if not self.approved and not wants_changes:
            raise ValueError("Describe the change, or choose activities to remove")
        return self
