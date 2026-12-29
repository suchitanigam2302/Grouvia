"""One preference in a form that Python can check and score."""

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.catalogue import ActivityTag, FoodOption, get_catalogue
from app.models.preference import PreferenceCategory, Sentiment


class Pace(StrEnum):
    RELAXED = "relaxed"
    MODERATE = "moderate"
    PACKED = "packed"


def allowed_values(category: PreferenceCategory) -> list[str] | None:
    """The values Python understands. None means free text."""
    match category:
        case PreferenceCategory.ACTIVITY:
            return [tag.value for tag in ActivityTag]
        case PreferenceCategory.FOOD:
            return [option.value for option in FoodOption]
        case PreferenceCategory.PACE:
            return [pace.value for pace in Pace]
        case PreferenceCategory.DESTINATION:
            return [destination.id for destination in get_catalogue().destinations]
        case PreferenceCategory.OTHER:
            return None


class PreferenceInput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category: PreferenceCategory
    value: str = Field(min_length=1, max_length=200)
    sentiment: Sentiment
    weight: int = Field(default=3, ge=1, le=5, description="1 = minor, 5 = very important")
    is_hard: bool = Field(default=False, description="True only if it must never be broken")

    @model_validator(mode="after")
    def value_is_known(self) -> Self:
        allowed = allowed_values(self.category)
        if allowed is not None and self.value not in allowed:
            raise ValueError(f"'{self.value}' is not a valid {self.category} value: {allowed}")
        return self
