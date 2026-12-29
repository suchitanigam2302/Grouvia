"""Deterministic rules for the whole group: shared options, plan checks and conflicts."""

from collections import defaultdict
from decimal import Decimal

from app.algorithms.fairness import Priorities, fairness_index, selection_score
from app.algorithms.proposal_rules import (
    allowed_destinations,
    estimate_cost,
    hard_values,
    hours_per_day,
)
from app.algorithms.satisfaction import group_satisfaction, score_member
from app.algorithms.scheduling import schedule_with_python
from app.catalogue import Activity, Catalogue, Destination
from app.models.preference import PreferenceCategory, Sentiment
from app.schemas.plan import Conflict, PlanDraft, ScoredPlan
from app.schemas.trip import MemberContext

Members = dict[int, MemberContext]


def common_options(
    catalogue: Catalogue, members: Members, group_budget: Decimal | None
) -> list[Destination]:
    """Destinations and activities that break nobody's hard constraints."""
    allowed = [
        {d.id: {a.id for a in d.activities} for d in allowed_destinations(catalogue, member)}
        for member in members.values()
    ]
    limit = spending_limit(members, group_budget)
    required = required_tags(members)
    result = []
    for destination in catalogue.destinations:
        if not all(destination.id in options for options in allowed):
            continue
        shared_ids = set.intersection(*(options[destination.id] for options in allowed))
        activities = tuple(a for a in destination.activities if a.id in shared_ids)
        tags = {tag for a in activities for tag in a.tags}
        if (
            activities
            and required <= tags
            and estimate_cost(destination, [], trip_days(members)) <= limit
        ):
            result.append(destination.model_copy(update={"activities": activities}))
    return result


def trip_days(members: Members) -> int:
    return next(iter(members.values())).days


def spending_limit(members: Members, group_budget: Decimal | None) -> Decimal:
    """Most that each person can spend. Everyone does the same plan, so the lowest budget wins."""
    limits = [member.budget for member in members.values()]
    if group_budget is not None:
        limits.append(group_budget / len(members))
    return min(limits)


def activity_hours_limit(members: Members) -> float:
    """Activity hours for the whole trip."""
    return hours_per_day_limit(members) * trip_days(members)


def hours_per_day_limit(members: Members) -> float:
    """The average pace of the group, but never above a member's hard limit."""
    per_member = [hours_per_day(m.preferences) for m in members.values()]
    hard = [
        hours_per_day(m.preferences)
        for m in members.values()
        if hard_values(m, PreferenceCategory.PACE, Sentiment.LIKE)
    ]
    return min([sum(per_member) / len(per_member), *hard])


def required_tags(members: Members) -> set[str]:
    return set().union(
        *(hard_values(m, PreferenceCategory.ACTIVITY, Sentiment.LIKE) for m in members.values())
    )


def find_plan_problems(
    plan: PlanDraft, options: list[Destination], members: Members, group_budget: Decimal | None
) -> list[str]:
    """Explain everything wrong with a group plan. An empty list means it is valid."""
    destination = next((d for d in options if d.id == plan.destination_id), None)
    if destination is None:
        return [f"Destination '{plan.destination_id}' is not in the options."]
    by_id = {a.id: a for a in destination.activities}
    unknown = [i for i in plan.activity_ids if i not in by_id]
    if unknown:
        return [f"{destination.id}: activities {unknown} are not in its options."]

    problems = []
    if len(set(plan.activity_ids)) != len(plan.activity_ids):
        problems.append(f"{destination.id}: an activity is listed more than once.")
    activities = [by_id[i] for i in plan.activity_ids]
    missing = required_tags(members) - {tag for a in activities for tag in a.tags}
    if missing:
        problems.append(f"{destination.id}: no activity for required {sorted(missing)}.")
    cost = estimate_cost(destination, activities, trip_days(members))
    limit = spending_limit(members, group_budget)
    if cost > limit:
        problems.append(f"{destination.id}: costs {cost} per person, but the limit is {limit:.2f}.")
    hours = sum(a.duration_hours for a in activities)
    hours_limit = activity_hours_limit(members)
    if hours > hours_limit:
        problems.append(f"{destination.id}: {hours} hours, but the limit is {hours_limit:.1f}.")
    if not problems and not schedule_with_python(
        activities, trip_days(members), hours_per_day_limit(members)
    ):
        problems.append(
            f"{destination.id}: these activities do not fit into {trip_days(members)} days with "
            "their opening hours and travel times. Use fewer, or some that are closer together."
        )
    return problems


def score_plan(
    plan: PlanDraft, options: list[Destination], members: Members, priorities: Priorities
) -> ScoredPlan:
    """Score a plan that find_plan_problems has already accepted."""
    destination = next(d for d in options if d.id == plan.destination_id)
    activities: list[Activity] = [a for a in destination.activities if a.id in plan.activity_ids]
    scores = [score_member(i, m, destination, activities) for i, m in members.items()]
    return ScoredPlan(
        **plan.model_dump(),
        cost_per_person=estimate_cost(destination, activities, trip_days(members)),
        member_scores=scores,
        group_score=group_satisfaction(scores),
        fairness=fairness_index(scores),
        selection_score=selection_score(scores, priorities),
    )


def rank_plans(plans: list[ScoredPlan], objected: set[str]) -> list[ScoredPlan]:
    """Fewest objections first, then the highest selection score."""
    return sorted(plans, key=lambda p: (len(set(p.activity_ids) & objected), -p.selection_score))


def best_per_destination(
    plans: list[ScoredPlan], objected: set[str], limit: int = 3
) -> list[ScoredPlan]:
    """Different destinations give members a real choice, unlike three similar plans."""
    best: dict[str, ScoredPlan] = {}
    for plan in rank_plans(plans, objected):
        best.setdefault(plan.destination_id, plan)
    return list(best.values())[:limit]


def find_conflicts(members: Members) -> list[Conflict]:
    """Find values that some members like and others dislike, and opposite paces."""
    sides: dict[tuple[str, str], dict[Sentiment, list[int]]] = defaultdict(
        lambda: {Sentiment.LIKE: [], Sentiment.DISLIKE: []}
    )
    for user_id, member in members.items():
        for p in member.preferences:
            if p.category is not PreferenceCategory.OTHER:  # free text cannot be compared
                sides[(p.category.value, p.value)][p.sentiment].append(user_id)
    conflicts = [
        Conflict(
            category=category,
            value=value,
            wanted_by=side[Sentiment.LIKE],
            unwanted_by=side[Sentiment.DISLIKE],
        )
        for (category, value), side in sides.items()
        if side[Sentiment.LIKE] and side[Sentiment.DISLIKE]
    ]
    relaxed = sides[("pace", "relaxed")][Sentiment.LIKE]
    packed = sides[("pace", "packed")][Sentiment.LIKE]
    if relaxed and packed:
        conflicts.append(
            Conflict(category="pace", value="packed", wanted_by=packed, unwanted_by=relaxed)
        )
    return conflicts
