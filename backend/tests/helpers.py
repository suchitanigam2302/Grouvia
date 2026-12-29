from datetime import date

from app.schemas.preference import PreferenceInput
from app.schemas.proposal import ActivityChoice, DestinationChoice
from app.schemas.trip import MemberContext


class FakeLLM:
    """Returns prepared answers in order and records the prompts it received."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def generate(self, system, prompt, output_type):
        self.prompts.append(prompt)
        return output_type.model_validate(self.answers.pop(0))


def pref(category, value, sentiment="like", hard=False, weight=3) -> PreferenceInput:
    return PreferenceInput(
        category=category, value=value, sentiment=sentiment, is_hard=hard, weight=weight
    )


def member(*preferences, budget=20000, days=4) -> MemberContext:
    return MemberContext(
        start_date=date(2027, 1, 1),
        end_date=date(2027, 1, days),
        budget=budget,
        preferences=list(preferences),
    )


def choice(destination_id, *activity_ids) -> DestinationChoice:
    return DestinationChoice(
        destination_id=destination_id,
        reason="Because",
        activities=[
            ActivityChoice(activity_id=i, reason="Because", flexible=True) for i in activity_ids
        ],
    )
