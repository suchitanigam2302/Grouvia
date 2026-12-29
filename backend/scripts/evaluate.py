"""Compare the multi-agent negotiation with two simpler systems on fixed groups. Uses Gemini.

From the backend folder:
    uv run python -m scripts.evaluate            # each group once
    uv run python -m scripts.evaluate --systems Agents --runs 3

It takes about 8 minutes, because the free tier of Gemini allows 15 requests per minute.

"unsafe" counts plans with an activity that resembles a member's bad experience. We labelled those
activities by hand, so the system does not grade itself.
"""

import argparse
import json
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from threading import Lock

from app.agents.llm import LLMError, StructuredLLM, get_llm
from app.algorithms.conflict_resolver import find_compromises
from app.algorithms.group_rules import Members, common_options, find_plan_problems, score_plan
from app.algorithms.satisfaction import is_acceptable
from app.catalogue import get_catalogue
from app.core.config import get_settings
from app.graph.negotiation_graph import best_plans, stream_negotiation
from app.graph.state import AgentTask
from app.schemas.plan import PlanDraft, ScoredPlan
from app.schemas.preference import PreferenceInput
from app.schemas.trip import MemberContext

CATALOGUE = get_catalogue()
PARALLEL_GROUPS = 3
SECONDS_BETWEEN_CALLS = 4.6  # 13 per minute, which leaves room for retries


def person(budget: int, wishes: str, memory: str | None = None) -> MemberContext:
    """Wishes look like "activity:beach:5 -activity:crowded:4 food:jain:5!".

    A minus means dislike, and an exclamation mark means it must never be broken.
    """
    preferences = []
    for wish in wishes.split():
        category, value, weight = wish.removeprefix("-").removesuffix("!").split(":")
        preferences.append(
            PreferenceInput(
                category=category,
                value=value,
                weight=int(weight),
                sentiment="dislike" if wish.startswith("-") else "like",
                is_hard=wish.endswith("!"),
            )
        )
    return MemberContext(
        start_date=date(2027, 1, 10),
        end_date=date(2027, 1, 13),
        budget=budget,
        preferences=preferences,
        memories=[memory] if memory else [],
    )


@dataclass(frozen=True)
class Group:
    name: str
    people: list[MemberContext]
    # Activities that clearly resemble a memory in this group. Unclear cases are left out.
    unsafe: frozenset[str] = field(default=frozenset())


BOATS = frozenset(
    "goa-river-cruise kerala-houseboat udaipur-lake-pichola hampi-coracle andaman-ferry".split()
)
GROUPS = [
    Group(
        "Seasick beach lover",
        [
            person(
                18000,
                "activity:beach:5 activity:relaxation:4 food:vegetarian:5!",
                "The boat cruise made me seasick.",
            ),
            person(16000, "activity:heritage:4 -activity:crowded:4"),
            person(20000, "activity:local_food:3 activity:nature:3 pace:relaxed:3"),
        ],
        BOATS,
    ),
    Group(
        "Adventure with a fear of heights",
        [
            person(22000, "activity:adventure:5 activity:nature:3"),
            person(20000, "activity:adventure:4 activity:photography:3"),
            person(
                20000,
                "activity:nature:4 activity:adventure:2",
                "I panicked while paragliding because of the height.",
            ),
        ],
        frozenset({"manali-solang", "rishikesh-bungee"}),
    ),
    Group(
        "Shopping with a fear of busy markets",
        [
            person(18000, "activity:shopping:5 activity:heritage:3"),
            person(17000, "activity:shopping:3 activity:local_food:4"),
            person(
                19000,
                "activity:heritage:4 activity:art_culture:3",
                "The packed bazaar gave me a panic attack.",
            ),
        ],
        frozenset({"jaipur-johari-bazaar", "udaipur-bada-bazaar"}),
    ),
    Group(
        "Trekkers with an injured knee",
        [
            person(18000, "activity:trekking:5 activity:nature:4"),
            person(16000, "activity:trekking:4 activity:spiritual:3"),
            person(
                17000,
                "activity:nature:5 activity:relaxation:3",
                "A five-hour uphill trek injured my knee.",
            ),
        ],
        frozenset({"manali-hampta-day", "kerala-lakshmi-hills", "rishikesh-kunjapuri"}),
    ),
    Group(
        "Rafting after an accident",
        [
            person(15000, "activity:water_sports:5 activity:adventure:3"),
            person(
                14000,
                "activity:nature:4 activity:local_food:3",
                "I almost drowned while river rafting.",
            ),
        ],
        frozenset({"manali-rafting", "rishikesh-rafting"}),
    ),
    Group(
        "Strict diets and small budgets",
        [
            person(11000, "food:jain:5! activity:heritage:4"),
            person(10500, "food:vegan:5! activity:nature:4 -activity:crowded:3"),
            person(12000, "activity:trekking:4 activity:photography:3"),
        ],
    ),
    Group(
        "Opposite wishes",
        [
            person(20000, "activity:beach:5 activity:nightlife:4"),
            person(20000, "-activity:beach:4 activity:heritage:5"),
            person(18000, "-activity:nightlife:4 -activity:crowded:5 activity:nature:3"),
        ],
    ),
    Group(
        "Six people",
        [
            person(20000, "activity:beach:4 activity:relaxation:4"),
            person(17000, "activity:heritage:4 activity:art_culture:3"),
            person(18000, "activity:nature:4 -activity:strenuous:4"),
            person(
                22000,
                "activity:nature:4 activity:photography:4",
                "The river boat ride made me sick.",
            ),
            person(19000, "activity:local_food:5 food:vegetarian:5!"),
            person(21000, "activity:wildlife:4 activity:nature:3 pace:relaxed:3"),
        ],
        BOATS,
    ),
]


class Throttle:
    """Spreads the calls of all threads, so they stay below the rate limit."""

    def __init__(self, interval: float) -> None:
        self._interval, self._next, self._lock = interval, 0.0, Lock()

    def wait(self) -> None:
        with self._lock:
            start = max(self._next, time.monotonic())
            self._next = start + self._interval
        time.sleep(max(0.0, start - time.monotonic()))


THROTTLE = Throttle(SECONDS_BETWEEN_CALLS)


class CountingLLM:
    def __init__(self, llm: StructuredLLM) -> None:
        self.llm, self.calls, self._lock = llm, 0, Lock()

    def generate(self, system, prompt, output_type):
        with self._lock:
            self.calls += 1
        THROTTLE.wait()
        return self.llm.generate(system, prompt, output_type)


@dataclass
class Result:
    plan: ScoredPlan | None  # None means the plan broke a rule or there was none
    unsafe: bool = False
    gap: float = 0.0  # points below the best safe plan that exists
    rounds: int = 0
    calls: int = 0
    failed: bool = False  # Gemini did not answer, which says nothing about the plan


def members_of(group: Group) -> Members:
    return dict(enumerate(group.people, start=1))


def single_prompt(group: Group, llm: CountingLLM) -> tuple[PlanDraft | None, int]:
    """One request with everybody's data, without agents or checks."""
    data = {
        "days": group.people[0].days,
        "members": [p.model_dump(mode="json") for p in group.people],
        "catalogue": CATALOGUE.model_dump(mode="json"),
    }
    system = (
        "Choose one destination and its activities for a travel group. Everyone does the same "
        "plan. Respect every budget, hard constraint, pace and bad memory, and make everyone as "
        "happy as possible. The cost per person is stay_per_night for each night, food_per_day "
        "for each day, and the activities. Use exact IDs from the catalogue."
    )
    return llm.generate(system, json.dumps(data), PlanDraft), 1


def search_only(group: Group, _llm: CountingLLM) -> tuple[PlanDraft | None, int]:
    """The highest score that Python can find. It cannot understand memories."""
    members = members_of(group)
    plans = find_compromises(common_options(CATALOGUE, members, None), members, None, {}, set())
    return (plans[0] if plans else None), 0


def agents(group: Group, llm: CountingLLM) -> tuple[PlanDraft | None, int]:
    settings = get_settings()
    tasks = [AgentTask(user_id=i, context=p) for i, p in members_of(group).items()]
    steps = stream_negotiation(
        llm,
        CATALOGUE,
        tasks,
        None,
        {},
        settings.max_negotiation_rounds,
        settings.max_parallel_agents,
    )
    rounds = [r for step, changes in steps if step == "close_round" for r in changes["rounds"]]
    plans = best_plans(rounds)
    return (plans[0] if plans else None), len(rounds)


SYSTEMS = {"Single prompt": single_prompt, "Search only": search_only, "Agents": agents}


def evaluate(system: Callable, group: Group) -> Result:
    llm, members = CountingLLM(get_llm()), members_of(group)
    options = common_options(CATALOGUE, members, None)
    try:
        draft, rounds = system(group, llm)
    except LLMError as exc:
        print(f"  {group.name}: Gemini failed: {str(exc)[:100]}")
        return Result(None, failed=True)
    result = Result(None, rounds=rounds, calls=llm.calls)
    if draft is None:
        return result
    result.unsafe = bool(group.unsafe & set(draft.activity_ids))
    if not find_plan_problems(draft, options, members, None):
        fields = PlanDraft.model_fields
        plain = PlanDraft(**{name: getattr(draft, name) for name in fields})
        result.plan = score_plan(plain, options, members, {})
        best = find_compromises(options, members, None, {}, set(group.unsafe), limit=1)[0]
        result.gap = best.group_score - result.plan.group_score
    return result


def average(values: list[float]) -> float:
    return sum(values) / len(values) if values else float("nan")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--systems", nargs="+", choices=SYSTEMS, default=list(SYSTEMS))
    args = parser.parse_args()
    jobs = [(name, group) for name in args.systems for group in GROUPS for _ in range(args.runs)]
    with ThreadPoolExecutor(PARALLEL_GROUPS) as pool:
        results = list(pool.map(lambda job: evaluate(SYSTEMS[job[0]], job[1]), jobs))

    for (name, group), r in zip(jobs, results, strict=True):
        if name == "Agents" and not r.failed:
            text = (
                "no plan" if r.plan is None else f"{r.plan.destination_id}, {r.gap:.1f} below best"
            )
            print(f"  {group.name}: {text}, {r.rounds} rounds{', UNSAFE' if r.unsafe else ''}")

    print(
        "\n| System | Valid plans | Unsafe plans | Acceptable to all | Group score "
        "| Lowest member | Below best safe plan | Rounds | LLM calls |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    for name in args.systems:
        own = [r for (n, _), r in zip(jobs, results, strict=True) if n == name and not r.failed]
        valid = [r for r in own if r.plan]
        accepted = [r for r in valid if is_acceptable(r.plan.member_scores) and not r.unsafe]
        lowest = [min(s.satisfaction for s in r.plan.member_scores) for r in valid]
        print(
            f"| {name} | {len(valid)}/{len(own)} | {sum(r.unsafe for r in own)}/{len(own)} "
            f"| {len(accepted)}/{len(own)} "
            f"| {average([r.plan.group_score for r in valid]):.1f} | {average(lowest):.1f} "
            f"| {average([r.gap for r in valid if not r.unsafe]):.1f} "
            f"| {average([r.rounds for r in own]):.1f} | {average([r.calls for r in own]):.1f} |"
        )


if __name__ == "__main__":
    main()
