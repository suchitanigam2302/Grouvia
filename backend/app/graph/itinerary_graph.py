"""Turns a chosen plan into a checked itinerary: optimize, arrange, check, and retry."""

import logging
from decimal import Decimal
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.itinerary_planner import arrange_days
from app.agents.llm import LLMError, StructuredLLM
from app.algorithms.budget_optimizer import optimize_plan
from app.algorithms.fairness import Priorities
from app.algorithms.group_rules import Members, common_options, hours_per_day_limit, trip_days
from app.algorithms.scheduling import (
    find_schedule_problems,
    schedule_draft,
    schedule_with_python,
)
from app.catalogue import Activity, Catalogue
from app.schemas.itinerary import ItineraryDraft, ScheduledItem
from app.schemas.plan import ScoredPlan

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 2


class NoFeasibleItineraryError(Exception):
    """The plan's destination no longer fits the group's limits."""


class ItineraryState(TypedDict, total=False):
    plan: ScoredPlan
    members: Members
    group_budget: Decimal | None
    priorities: Priorities
    avoid: set[str]
    activities: list[Activity]
    draft: ItineraryDraft | None
    items: list[ScheduledItem]
    problems: list[str]
    attempts: int
    planned_by: str


def build_itinerary_graph(llm: StructuredLLM, catalogue: Catalogue) -> CompiledStateGraph:
    def optimize_budget(state: ItineraryState) -> dict[str, Any]:
        members = state["members"]
        options = common_options(catalogue, members, state["group_budget"])
        plan = optimize_plan(
            state["plan"],
            options,
            members,
            state["group_budget"],
            state["priorities"],
            state["avoid"],
        )
        if plan is None:
            raise NoFeasibleItineraryError("This plan no longer fits the group's limits")
        destination = next(d for d in options if d.id == plan.destination_id)
        return {
            "plan": plan,
            "activities": [a for a in destination.activities if a.id in plan.activity_ids],
            "attempts": 0,
            "problems": [],
        }

    def arrange(state: ItineraryState) -> dict[str, Any]:
        members = state["members"]
        try:
            draft = arrange_days(
                llm,
                state["activities"],
                trip_days(members),
                hours_per_day_limit(members),
                state["problems"],
            )
        except LLMError as exc:
            # The Python schedule can replace the draft, but the failure must stay visible.
            logger.warning("Itinerary planner failed: %s", exc)
            draft = None
        return {"draft": draft, "attempts": state["attempts"] + 1}

    def check_feasibility(state: ItineraryState) -> dict[str, Any]:
        if state["draft"] is None:
            return {"problems": ["The planner gave no usable answer."]}
        members, activities = state["members"], state["activities"]
        items = schedule_draft(state["draft"], {a.id: a for a in activities})
        problems = find_schedule_problems(
            items, activities, trip_days(members), hours_per_day_limit(members)
        )
        return {"items": items, "problems": problems, "planned_by": "llm"}

    def use_python_schedule(state: ItineraryState) -> dict[str, Any]:
        members = state["members"]
        items = schedule_with_python(
            state["activities"], trip_days(members), hours_per_day_limit(members)
        )
        if items is None:  # find_plan_problems has already ruled this out
            raise NoFeasibleItineraryError("The activities do not fit into the trip")
        return {"items": items, "problems": [], "planned_by": "python"}

    graph = StateGraph(ItineraryState)
    for node in (optimize_budget, arrange, check_feasibility, use_python_schedule):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "optimize_budget")
    graph.add_edge("optimize_budget", "arrange")
    graph.add_edge("arrange", "check_feasibility")
    graph.add_conditional_edges(
        "check_feasibility", _after_check, ["arrange", "use_python_schedule", END]
    )
    graph.add_edge("use_python_schedule", END)
    return graph.compile()


def _after_check(state: ItineraryState) -> str:
    if not state["problems"]:
        return END
    return "arrange" if state["attempts"] < MAX_ATTEMPTS else "use_python_schedule"


def create_itinerary(
    llm: StructuredLLM,
    catalogue: Catalogue,
    plan: ScoredPlan,
    members: Members,
    group_budget: Decimal | None,
    priorities: Priorities,
    avoid: set[str],
) -> ItineraryState:
    """Return the final state: plan, items and planned_by ("llm" or "python")."""
    return build_itinerary_graph(llm, catalogue).invoke(
        {
            "plan": plan,
            "members": members,
            "group_budget": group_budget,
            "priorities": priorities,
            "avoid": avoid,
        }
    )
