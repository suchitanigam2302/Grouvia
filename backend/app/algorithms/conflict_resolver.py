"""Conflict Resolver: finds the best compromises by checking every possible plan."""

from decimal import Decimal
from itertools import combinations

from app.algorithms.fairness import Priorities
from app.algorithms.group_rules import (
    Members,
    best_per_destination,
    common_options,
    find_plan_problems,
    score_plan,
)
from app.catalogue import Catalogue, Destination
from app.schemas.plan import Blocker, PlanDraft, ScoredPlan


def find_compromises(
    options: list[Destination],
    members: Members,
    group_budget: Decimal | None,
    priorities: Priorities,
    avoid: set[str],
    limit: int = 3,
) -> list[ScoredPlan]:
    """Return the best plan of each destination without any avoided activity, best first.

    7 activities give 127 combinations per destination, so checking all of them is fast.
    Every extra activity doubles the work; a much larger catalogue would need a heuristic.
    """
    plans = []
    for destination in options:
        ids = [a.id for a in destination.activities if a.id not in avoid]
        for size in range(1, len(ids) + 1):
            for chosen in combinations(ids, size):
                draft = PlanDraft(
                    destination_id=destination.id,
                    activity_ids=list(chosen),
                    compromise=f"The best balance found for {destination.name}.",
                )
                if not find_plan_problems(draft, options, members, group_budget):
                    plans.append(score_plan(draft, options, members, priorities))
    return best_per_destination(plans, avoid, limit)


def find_blockers(
    catalogue: Catalogue, members: Members, group_budget: Decimal | None
) -> list[Blocker]:
    """When nothing suits everyone, find each single limit whose removal would help.

    An empty list means that at least two limits would have to change.
    """
    blockers = []
    if group_budget is not None and common_options(catalogue, members, None):
        blockers.append(Blocker(user_id=None, limit="group budget"))
    for user_id, member in members.items():
        no_budget_limit = member.model_copy(update={"budget": Decimal(10**9)})
        if common_options(catalogue, members | {user_id: no_budget_limit}, group_budget):
            blockers.append(Blocker(user_id=user_id, limit="budget"))
        for preference in member.preferences:
            if not preference.is_hard:
                continue
            others = [p for p in member.preferences if p is not preference]
            relaxed = member.model_copy(update={"preferences": others})
            if common_options(catalogue, members | {user_id: relaxed}, group_budget):
                limit = f"{preference.sentiment} {preference.category}: {preference.value}"
                blockers.append(Blocker(user_id=user_id, limit=limit))
    return blockers
