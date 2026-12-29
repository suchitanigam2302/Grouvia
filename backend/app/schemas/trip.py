from datetime import date
from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.schemas.preference import PreferenceInput

MAX_TRIP_DAYS = 30
Money = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


class TripDates(BaseModel):
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def dates_are_valid(self) -> Self:
        if self.end_date < self.start_date:
            raise ValueError("The trip cannot end before it starts")
        if self.days > MAX_TRIP_DAYS:
            raise ValueError(f"A trip can last at most {MAX_TRIP_DAYS} days")
        return self

    @property
    def days(self) -> int:
        return (self.end_date - self.start_date).days + 1


class TripCreate(TripDates):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    group_budget: Money | None = None


class BudgetInput(BaseModel):
    amount: Money


class MemberContext(TripDates):
    """Everything one personal agent may know. It holds one member's data only."""

    budget: Money
    preferences: list[PreferenceInput]
    memories: list[str] = []
