"""Deterministic rules for one member's proposal. No LLM and no database."""

from collections.abc import Iterable
from decimal import Decimal

from app.catalogue import Activity, Catalogue, Destination
from app.models.preference import PreferenceCategory, Sentiment
from app.schemas.preference import Pace, PreferenceInput
from app.schemas.proposal import DestinationChoice
from app.schemas.trip import MemberContext

HOURS_PER_DAY = {Pace.RELAXED: 5, Pace.MODERATE: 7, Pace.PACKED: 9}


def estimate_cost(destination: Destination, activities: Iterable[Activity], days: int) -> Decimal:
    """Cost per person. A 4-day trip has 3 nights. Travel from home is not included."""
    stay = destination.stay_per_night * (days - 1)
    food = destination.food_per_day * days
    return stay + food + sum((a.cost for a in activities), Decimal(0))


def hours_per_day(preferences: list[PreferenceInput]) -> int:
    """Longest activity day this member wants. The strongest liked pace wins."""
    paces = [
        p
        for p in preferences
        if p.category is PreferenceCategory.PACE and p.sentiment is Sentiment.LIKE
    ]
    if not paces:
        return HOURS_PER_DAY[Pace.MODERATE]
    return HOURS_PER_DAY[Pace(max(paces, key=lambda p: (p.is_hard, p.weight)).value)]


def allowed_destinations(catalogue: Catalogue, member: MemberContext) -> list[Destination]:
    """Remove everything that breaks a hard constraint, before the LLM sees it."""
    wanted = hard_values(member, PreferenceCategory.DESTINATION, Sentiment.LIKE)
    unwanted = hard_values(member, PreferenceCategory.DESTINATION, Sentiment.DISLIKE)
    required_food = hard_values(member, PreferenceCategory.FOOD, Sentiment.LIKE)
    required_tags = hard_values(member, PreferenceCategory.ACTIVITY, Sentiment.LIKE)
    banned_tags = hard_values(member, PreferenceCategory.ACTIVITY, Sentiment.DISLIKE)

    result = []
    for destination in catalogue.destinations:
        activities = tuple(a for a in destination.activities if not a.tags & banned_tags)
        available_tags = {tag for activity in activities for tag in activity.tags}
        if (
            activities
            and destination.id not in unwanted
            and (not wanted or destination.id in wanted)
            and required_food <= destination.food_options
            and required_tags <= available_tags
            and estimate_cost(destination, [], member.days) <= member.budget
        ):
            result.append(destination.model_copy(update={"activities": activities}))
    return result


def find_problems(
    choice: DestinationChoice, allowed: list[Destination], member: MemberContext
) -> list[str]:
    """Explain everything wrong with one choice. An empty list means it is valid."""
    destination = next((d for d in allowed if d.id == choice.destination_id), None)
    if destination is None:
        return [f"Destination '{choice.destination_id}' is not in the allowed list."]

    ids = [a.activity_id for a in choice.activities]
    by_id = {a.id: a for a in destination.activities}
    unknown = [i for i in ids if i not in by_id]
    if unknown:
        return [f"{destination.id}: activities {unknown} are not in its allowed list."]

    problems = []
    if len(set(ids)) != len(ids):
        problems.append(f"{destination.id}: an activity is listed more than once.")

    activities = [by_id[i] for i in ids]
    chosen_tags = {tag for activity in activities for tag in activity.tags}
    missing = hard_values(member, PreferenceCategory.ACTIVITY, Sentiment.LIKE) - chosen_tags
    if missing:
        problems.append(f"{destination.id}: no activity for required {sorted(missing)}.")

    cost = estimate_cost(destination, activities, member.days)
    if cost > member.budget:
        problems.append(f"{destination.id}: costs {cost}, but the budget is {member.budget}.")

    hours = sum(a.duration_hours for a in activities)
    limit = hours_per_day(member.preferences) * member.days
    if hours > limit:
        problems.append(f"{destination.id}: {hours} activity hours, but the limit is {limit}.")
    return problems


def price_choice(choice: DestinationChoice, allowed: list[Destination], days: int) -> Decimal:
    """Cost of a choice that find_problems has already accepted."""
    destination = next(d for d in allowed if d.id == choice.destination_id)
    chosen = {a.activity_id for a in choice.activities}
    return estimate_cost(destination, [a for a in destination.activities if a.id in chosen], days)


def unverified_constraints(preferences: list[PreferenceInput]) -> list[str]:
    """Hard constraints the catalogue has no data for, such as an allergy."""
    return [
        f"{p.sentiment}: {p.value}"
        for p in preferences
        if p.is_hard
        and (
            p.category is PreferenceCategory.OTHER
            or (p.category is PreferenceCategory.FOOD and p.sentiment is Sentiment.DISLIKE)
        )
    ]


def hard_values(
    member: MemberContext, category: PreferenceCategory, sentiment: Sentiment
) -> set[str]:
    """Values the member marked as never to be broken."""
    return {
        p.value
        for p in member.preferences
        if p.is_hard and p.category is category and p.sentiment is sentiment
    }
