from datetime import time
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field


def _check_clock_time(value: str) -> str:
    time.fromisoformat(value)  # raises ValueError for something like "25:00"
    return value


class DraftItem(BaseModel):
    day_number: int
    activity_id: str
    start_time: Annotated[str, AfterValidator(_check_clock_time)] = Field(
        description="Ideal start, 24-hour HH:MM"
    )


class ItineraryDraft(BaseModel):
    """What the LLM writes. Python calculates the real times from it.

    It is one flat list without limits or patterns, because Gemini rejects complex schemas.
    Python checks the content instead.
    """

    items: list[DraftItem]


class ScheduledItem(BaseModel):
    day_number: int
    activity_id: str
    start_time: time
    end_time: time
