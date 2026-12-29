"""Group Negotiator: combines everyone's wishes into plans for the whole group."""

import json
from decimal import Decimal

from app.agents.llm import StructuredLLM
from app.algorithms.fairness import Priorities
from app.algorithms.group_rules import (
    Members,
    activity_hours_limit,
    find_plan_problems,
    required_tags,
    score_plan,
    spending_limit,
    trip_days,
)
from app.algorithms.proposal_rules import estimate_cost
from app.catalogue import Destination
from app.models.preference import PreferenceCategory, Sentiment
from app.schemas.plan import Conflict, PlanDrafts, RoundRecord, ScoredPlan, SharedProposal

MAX_ATTEMPTS = 2

SYSTEM_PROMPT = """You are a neutral negotiator for a travel group. You represent nobody.
Suggest up to 3 different group plans. Everyone travels together and does the same activities.

Rules:
- Use the exact IDs from the options. Activities must belong to the plan's destination.
- Stay within activity_budget_per_person and total_activity_hours.
- Include at least one activity for every tag in required_tags.
- Every member should get something they like. Helping the least satisfied member matters most.
- Use liked_by and disliked_by to find activities that suit several members.
- When members want opposite things, look for a compromise, such as a quiet beach for one who
  loves beaches and one who dislikes crowds.
- If there was a previous round, improve on its plan: replace activities with objections,
  consider requests, and use what members give up.
- suggestions are strong plans found by a search. Use one, or improve it with members' requests.
- priority_members were less satisfied on past trips. Favour them when plans are otherwise equal.
- In compromise, explain the balance without naming or numbering members.
"""


def suggest_plans(
    llm: StructuredLLM,
    options: list[Destination],
    members: Members,
    group_budget: Decimal | None,
    proposals: list[SharedProposal],
    conflicts: list[Conflict],
    previous: RoundRecord | None,
    suggestions: list[ScoredPlan],
    priorities: Priorities,
) -> list[ScoredPlan]:
    """Return valid, scored plans. The list is empty if the LLM never followed the rules."""
    base_prompt = _build_prompt(
        options,
        members,
        group_budget,
        proposals,
        conflicts,
        previous,
        suggestions,
        priorities,
    )
    prompt = base_prompt
    valid: list[ScoredPlan] = []
    for _ in range(MAX_ATTEMPTS):
        drafts = llm.generate(SYSTEM_PROMPT, prompt, PlanDrafts)
        problems = []
        for plan in drafts.plans:
            plan_problems = find_plan_problems(plan, options, members, group_budget)
            if plan_problems:
                problems += plan_problems
            else:
                valid.append(score_plan(plan, options, members, priorities))
        if valid:
            break  # one valid plan is enough to continue
        prompt = (
            f"{base_prompt}\n\nYour previous answer:\n{drafts.model_dump_json()}"
            "\n\nFix these problems:\n- " + "\n- ".join(problems)
        )
    return valid


def _build_prompt(
    options: list[Destination],
    members: Members,
    group_budget: Decimal | None,
    proposals: list[SharedProposal],
    conflicts: list[Conflict],
    previous: RoundRecord | None,
    suggestions: list[ScoredPlan],
    priorities: Priorities,
) -> str:
    # The LLM sees "member_1", never a real name or database ID.
    label = {user_id: f"member_{n}" for n, user_id in enumerate(members, start=1)}
    limit = spending_limit(members, group_budget)
    data = {
        "days": trip_days(members),
        "trip_month": next(iter(members.values())).start_date.month,
        "total_activity_hours": activity_hours_limit(members),
        "required_tags": sorted(required_tags(members)),
        "members": {
            label[i]: [p.model_dump(mode="json") for p in m.preferences] for i, m in members.items()
        },
        "proposals": {
            label[p.user_id]: [c.model_dump() for c in p.choices] for p in proposals if p.choices
        },
        "conflicts": [
            {
                "about": f"{c.category}: {c.value}",
                "wanted_by": [label[i] for i in c.wanted_by],
                "unwanted_by": [label[i] for i in c.unwanted_by],
            }
            for c in conflicts
        ],
        "options": [
            {
                "destination_id": d.id,
                "name": d.name,
                "best_months": d.best_months,
                "activity_budget_per_person": round(
                    float(limit - estimate_cost(d, [], trip_days(members))), 2
                ),
                "activities": [
                    {
                        "activity_id": a.id,
                        "name": a.name,
                        "tags": sorted(a.tags),
                        "cost": float(a.cost),
                        "hours": a.duration_hours,
                        "liked_by": _who(members, label, a.tags, Sentiment.LIKE),
                        "disliked_by": _who(members, label, a.tags, Sentiment.DISLIKE),
                    }
                    for a in d.activities
                ],
            }
            for d in options
        ],
    }
    if previous is not None:
        data["previous_round"] = _describe_round(previous, label)
    if suggestions:
        data["suggestions"] = [
            {
                "destination_id": s.destination_id,
                "activity_ids": s.activity_ids,
                "group_score": s.group_score,
            }
            for s in suggestions
        ]
    favoured = [label[i] for i, priority in priorities.items() if priority > 1]
    if favoured:
        data["priority_members"] = favoured
    return json.dumps(data)


def _describe_round(record: RoundRecord, label: dict[int, str]) -> dict:
    described = {
        "reviews": [
            {
                "member": label[r.user_id],
                "objections": r.objections,
                "requests": r.requests,
                "gives_up": r.gives_up,
            }
            for r in record.reviews
        ]
    }
    if record.plans:
        plan = record.plans[0]
        described["plan"] = {
            "destination_id": plan.destination_id,
            "activity_ids": plan.activity_ids,
            "group_score": plan.group_score,
            "member_scores": {label[s.user_id]: s.satisfaction for s in plan.member_scores},
        }
    return described


def _who(members: Members, label: dict[int, str], tags: frozenset, sentiment: Sentiment) -> list:
    return [
        label[i]
        for i, m in members.items()
        if any(
            p.category is PreferenceCategory.ACTIVITY
            and p.sentiment is sentiment
            and p.value in tags
            for p in m.preferences
        )
    ]
