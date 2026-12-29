"""Budget Optimizer: repairs a plan that no longer fits, for example after a budget change."""

from decimal import Decimal
from itertools import combinations

from app.algorithms.fairness import Priorities
from app.algorithms.group_rules import Members, find_plan_problems, score_plan
from app.catalogue import Destination
from app.schemas.plan import PlanDraft, ScoredPlan


def optimize_plan(
    plan: ScoredPlan,
    options: list[Destination],
    members: Members,
    group_budget: Decimal | None,
    priorities: Priorities,
    avoid: set[str],
) -> ScoredPlan | None:
    """Return the plan itself if it is valid, otherwise the closest valid version of it.

    Fewest changes come first, because members negotiated this plan. Between equally close
    versions, the most satisfying one wins. None means the destination no longer works.
    """
    if not find_plan_problems(plan, options, members, group_budget):
        return score_plan(_draft(plan, plan.activity_ids), options, members, priorities)

    destination = next((d for d in options if d.id == plan.destination_id), None)
    if destination is None:
        return None
    agreed = set(plan.activity_ids)
    ids = [a.id for a in destination.activities if a.id in agreed or a.id not in avoid]
    valid = []
    for size in range(1, len(ids) + 1):
        for chosen in combinations(ids, size):
            draft = _draft(plan, list(chosen))
            if not find_plan_problems(draft, options, members, group_budget):
                valid.append(score_plan(draft, options, members, priorities))
    return min(
        valid,
        key=lambda p: (len(agreed ^ set(p.activity_ids)), -p.selection_score),
        default=None,
    )


def _draft(plan: ScoredPlan, activity_ids: list[str]) -> PlanDraft:
    return PlanDraft(
        destination_id=plan.destination_id, activity_ids=activity_ids, compromise=plan.compromise
    )
