"""Fairness inside one plan and across a group's past trips."""

from app.algorithms.satisfaction import group_satisfaction
from app.schemas.plan import MemberScore

MAX_EXTRA_PRIORITY = 0.3
FULL_PRIORITY_GAP = 30  # points below the group average that earn the full extra priority

Priorities = dict[int, float]


def fairness_index(scores: list[MemberScore]) -> float:
    """Jain's fairness index: 1 means everyone is equally satisfied, 1/n is the worst case."""
    values = [s.satisfaction for s in scores]
    squares = sum(v * v for v in values)
    if squares == 0:
        return 1.0  # everyone has zero, which is equal
    return round(sum(values) ** 2 / (len(values) * squares), 3)


def priorities_from_history(user_ids: list[int], past_trips: list[dict[int, float]]) -> Priorities:
    """Give 1.0 to 1.3 to each member. Those who scored below average before get more.

    Each past trip maps user IDs to satisfaction scores.
    """
    priorities = {}
    for user_id in user_ids:
        gaps = [
            sum(trip.values()) / len(trip) - trip[user_id] for trip in past_trips if user_id in trip
        ]
        average_gap = sum(gaps) / len(gaps) if gaps else 0.0
        share = min(1.0, max(0.0, average_gap / FULL_PRIORITY_GAP))
        priorities[user_id] = round(1 + MAX_EXTRA_PRIORITY * share, 3)
    return priorities


def selection_score(scores: list[MemberScore], priorities: Priorities) -> float:
    """The group score used to rank plans. Dissatisfaction counts more for priority members.

    With priority 1.3, a member at 60 (40 points unhappy) counts as 48 (52 points unhappy).
    The scores shown to users never change.
    """
    adjusted = [
        s.model_copy(
            update={
                "satisfaction": max(
                    0.0, 100 - priorities.get(s.user_id, 1.0) * (100 - s.satisfaction)
                )
            }
        )
        for s in scores
    ]
    return group_satisfaction(adjusted)
