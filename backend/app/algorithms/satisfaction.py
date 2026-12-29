"""Calculates how happy each member is with a plan. No LLM is involved."""

from app.algorithms.proposal_rules import estimate_cost, hours_per_day
from app.catalogue import Activity, Destination
from app.models.preference import PreferenceCategory, Sentiment
from app.schemas.plan import MemberScore
from app.schemas.preference import PreferenceInput
from app.schemas.trip import MemberContext

PART_WEIGHTS = {"activities": 0.50, "destination": 0.20, "budget": 0.15, "food": 0.10, "pace": 0.05}
AVERAGE_WEIGHT, MINIMUM_WEIGHT = 0.6, 0.4

# A plan is acceptable only if both limits are reached.
MIN_MEMBER_SCORE = 50
MIN_GROUP_SCORE = 65


def score_member(
    user_id: int, member: MemberContext, destination: Destination, activities: list[Activity]
) -> MemberScore:
    parts = {
        "activities": _activity_match(member, activities),
        "destination": _destination_match(member, destination),
        "budget": _budget_comfort(member, destination, activities),
        "food": _food_match(member, destination),
        "pace": _pace_match(member, activities),
    }
    # A part the member said nothing about is left out, so it cannot raise or lower the score.
    known = {name: value for name, value in parts.items() if value is not None}
    total_weight = sum(PART_WEIGHTS[name] for name in known)
    score = sum(PART_WEIGHTS[name] * value for name, value in known.items()) / total_weight
    return MemberScore(
        user_id=user_id,
        satisfaction=round(100 * score, 2),
        parts={name: round(value, 2) for name, value in known.items()},
    )


def group_satisfaction(scores: list[MemberScore]) -> float:
    """Mostly the average, but the least happy member counts extra."""
    values = [s.satisfaction for s in scores]
    average = sum(values) / len(values)
    return round(AVERAGE_WEIGHT * average + MINIMUM_WEIGHT * min(values), 2)


def is_acceptable(scores: list[MemberScore]) -> bool:
    return (
        min(s.satisfaction for s in scores) >= MIN_MEMBER_SCORE
        and group_satisfaction(scores) >= MIN_GROUP_SCORE
    )


def _activity_match(member: MemberContext, activities: list[Activity]) -> float | None:
    """Liked: 0.7 for one matching activity, 1 for two. Disliked: 1 minus their share."""
    preferences = _preferences(member, PreferenceCategory.ACTIVITY)
    if not preferences:
        return None
    total = 0.0
    for preference in preferences:
        count = sum(preference.value in activity.tags for activity in activities)
        if preference.sentiment is Sentiment.LIKE:
            match = {0: 0.0, 1: 0.7}.get(count, 1.0)
        else:
            match = 1 - count / len(activities)
        total += preference.weight * match
    return total / sum(p.weight for p in preferences)


def _destination_match(member: MemberContext, destination: Destination) -> float | None:
    preferences = _preferences(member, PreferenceCategory.DESTINATION)
    if not preferences:
        return None
    for preference in preferences:
        if preference.value == destination.id:
            return 1.0 if preference.sentiment is Sentiment.LIKE else 0.0
    return 0.5


def _budget_comfort(
    member: MemberContext, destination: Destination, activities: list[Activity]
) -> float:
    """1 up to 70% of the budget, falling steadily to 0.5 at 100%."""
    used = float(estimate_cost(destination, activities, member.days) / member.budget)
    return min(1.0, max(0.0, 1 - (used - 0.7) * 0.5 / 0.3))


def _food_match(member: MemberContext, destination: Destination) -> float | None:
    liked = [
        p for p in _preferences(member, PreferenceCategory.FOOD) if p.sentiment is Sentiment.LIKE
    ]
    if not liked:
        return None
    available = sum(p.weight for p in liked if p.value in destination.food_options)
    return available / sum(p.weight for p in liked)


def _pace_match(member: MemberContext, activities: list[Activity]) -> float | None:
    if not _preferences(member, PreferenceCategory.PACE):
        return None
    hours = sum(a.duration_hours for a in activities) / member.days
    return min(1.0, hours_per_day(member.preferences) / hours)


def _preferences(member: MemberContext, category: PreferenceCategory) -> list[PreferenceInput]:
    return [p for p in member.preferences if p.category is category]
