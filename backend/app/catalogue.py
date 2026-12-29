"""Loads and validates the destination catalogue, the only source of places and prices."""

from collections import Counter
from datetime import time
from decimal import Decimal
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

CATALOGUE_FILE = Path(__file__).parent / "data" / "catalogue.json"


class ActivityTag(StrEnum):
    BEACH = "beach"
    TREKKING = "trekking"
    ADVENTURE = "adventure"
    WATER_SPORTS = "water_sports"
    NATURE = "nature"
    WILDLIFE = "wildlife"
    HERITAGE = "heritage"
    ART_CULTURE = "art_culture"
    SPIRITUAL = "spiritual"
    LOCAL_FOOD = "local_food"
    SHOPPING = "shopping"
    NIGHTLIFE = "nightlife"
    RELAXATION = "relaxation"
    PHOTOGRAPHY = "photography"
    CROWDED = "crowded"
    STRENUOUS = "strenuous"
    HIGH_ALTITUDE = "high_altitude"


class FoodOption(StrEnum):
    VEGETARIAN = "vegetarian"
    VEGAN = "vegan"
    JAIN = "jain"
    HALAL = "halal"
    SEAFOOD = "seafood"
    NON_VEGETARIAN = "non_vegetarian"
    STREET_FOOD = "street_food"


class CatalogueModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class Activity(CatalogueModel):
    id: str
    name: str
    tags: frozenset[ActivityTag] = Field(min_length=1)
    cost: Decimal = Field(ge=0)
    duration_hours: float = Field(gt=0, le=12)
    open_from: time
    open_until: time


class Destination(CatalogueModel):
    id: str
    name: str
    state: str
    description: str
    best_months: tuple[int, ...]
    stay_per_night: Decimal = Field(gt=0)
    food_per_day: Decimal = Field(gt=0)
    food_options: frozenset[FoodOption]
    activities: tuple[Activity, ...]


class Catalogue(BaseModel):
    currency: str
    note: str
    destinations: tuple[Destination, ...]

    @model_validator(mode="after")
    def ids_are_unique(self) -> Self:
        ids = [d.id for d in self.destinations]
        ids += [a.id for d in self.destinations for a in d.activities]
        duplicates = [item for item, count in Counter(ids).items() if count > 1]
        if duplicates:
            raise ValueError(f"Duplicate catalogue IDs: {duplicates}")
        return self


def without_activities(catalogue: Catalogue, activity_ids: set[str]) -> Catalogue:
    """A copy of the catalogue without some activities. Destinations left empty disappear."""
    destinations = []
    for destination in catalogue.destinations:
        kept = tuple(a for a in destination.activities if a.id not in activity_ids)
        if kept:
            destinations.append(destination.model_copy(update={"activities": kept}))
    return catalogue.model_copy(update={"destinations": tuple(destinations)})


@lru_cache
def get_catalogue() -> Catalogue:
    return Catalogue.model_validate_json(CATALOGUE_FILE.read_text(encoding="utf-8"))
