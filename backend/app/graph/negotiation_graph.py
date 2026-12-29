"""The negotiation workflow: propose, plan, review, and repeat until agreement or the limit."""

import logging
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Send

from app.agents.group_negotiator import suggest_plans
from app.agents.llm import UNAVAILABLE_MESSAGE, LLMError, StructuredLLM
from app.agents.plan_review import review_plan
from app.algorithms.conflict_resolver import find_blockers, find_compromises
from app.algorithms.fairness import Priorities
from app.algorithms.group_rules import (
    Members,
    best_per_destination,
    common_options,
    find_conflicts,
)
from app.algorithms.satisfaction import is_acceptable
from app.catalogue import Catalogue
from app.graph.proposal_graph import run_personal_agent
from app.graph.state import AgentResult, AgentTask, NegotiationState, ReviewTask
from app.schemas.plan import (
    MemberReview,
    RoundRecord,
    ScoredPlan,
    SharedActivity,
    SharedChoice,
    SharedProposal,
)

logger = logging.getLogger(__name__)


def build_negotiation_graph(llm: StructuredLLM, catalogue: Catalogue) -> CompiledStateGraph:
    def find_options(state: NegotiationState) -> dict[str, Any]:
        members = _members(state)
        options = common_options(catalogue, members, state["group_budget"])
        # Searched before round 1, so agents never agree on a plan that is merely acceptable.
        suggestions = find_compromises(
            options, members, state["group_budget"], state["priorities"], avoid=set()
        )
        return {
            "options": options,
            "conflicts": find_conflicts(members),
            "blockers": [] if options else find_blockers(catalogue, members, state["group_budget"]),
            "round_number": 0,
            "suggestions": suggestions,
        }

    def propose(task: AgentTask) -> dict[str, Any]:
        return {"proposals": [share(run_personal_agent(llm, catalogue, task))]}

    def negotiate(state: NegotiationState) -> dict[str, Any]:
        rounds, suggestions = state["rounds"], state["suggestions"]
        try:
            plans = suggest_plans(
                llm,
                state["options"],
                _members(state),
                state["group_budget"],
                state["proposals"],
                state["conflicts"],
                rounds[-1] if rounds else None,
                suggestions,
                state["priorities"],
            )
        except LLMError as exc:
            if not rounds:
                raise  # Gemini is probably down, so stop instead of repeating failing calls
            logger.warning("Negotiator failed, using the resolver's plans: %s", exc)
            plans = []  # the resolver's plans are enough to continue
        # Earlier plans stay in the race, so a later round can never be worse.
        earlier = [p for record in rounds for p in record.plans]
        return {
            "plans": best_per_destination([*plans, *suggestions, *earlier], _objected(state)),
            "round_number": state["round_number"] + 1,
        }

    def review(item: ReviewTask) -> dict[str, Any]:
        user_id = item.task.user_id
        try:
            result = review_plan(
                llm,
                user_id,
                item.task.context,
                item.plans,
                item.destinations,
                item.proposals,
                item.round_number,
            )
        except LLMError as exc:
            logger.warning("Review by the agent of user %s failed: %s", user_id, exc)
            result = MemberReview(
                user_id=user_id, round_number=item.round_number, problem=UNAVAILABLE_MESSAGE
            )
        return {"reviews": [result]}

    def close_round(state: NegotiationState) -> dict[str, Any]:
        number = state["round_number"]
        reviews = [r for r in state["reviews"] if r.round_number == number]
        plans = state["plans"]
        # Objections from earlier rounds still count, even if the agent does not repeat them.
        # A failed review might hide an objection, so it also prevents consensus.
        consensus = (
            bool(plans)
            and is_acceptable(plans[0].member_scores)
            and not _objected(state) & set(plans[0].activity_ids)
            and not any(r.problem for r in reviews)
        )
        record = RoundRecord(round_number=number, plans=plans, reviews=reviews, consensus=consensus)
        return {"rounds": [record]}

    def resolve_conflicts(state: NegotiationState) -> dict[str, Any]:
        return {
            "suggestions": find_compromises(
                state["options"],
                _members(state),
                state["group_budget"],
                state["priorities"],
                avoid=_objected(state),
            )
        }

    graph = StateGraph(NegotiationState)
    for node in (find_options, propose, negotiate, review, close_round, resolve_conflicts):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "find_options")
    graph.add_conditional_edges("find_options", _start_proposals, ["propose", END])
    graph.add_edge("propose", "negotiate")
    graph.add_conditional_edges("negotiate", _start_reviews, ["review", "close_round"])
    graph.add_edge("review", "close_round")
    graph.add_conditional_edges("close_round", _continue_or_stop, ["resolve_conflicts", END])
    graph.add_edge("resolve_conflicts", "negotiate")
    return graph.compile()


def _start_proposals(state: NegotiationState) -> list[Send] | str:
    if not state["options"]:
        return END  # nothing suits everyone, so do not spend LLM calls
    return [Send("propose", task) for task in state["tasks"]]


def _start_reviews(state: NegotiationState) -> list[Send] | str:
    if not state["plans"]:
        return "close_round"
    by_id = {d.id: d for d in state["options"]}
    return [
        Send(
            "review",
            ReviewTask(
                task=task,
                plans=state["plans"],
                destinations=[by_id[p.destination_id] for p in state["plans"]],
                proposals=state["proposals"],
                round_number=state["round_number"],
            ),
        )
        for task in state["tasks"]
    ]


def _continue_or_stop(state: NegotiationState) -> str:
    last = state["rounds"][-1]
    if last.consensus or state["round_number"] >= state["max_rounds"]:
        return END
    if _nothing_can_improve(state, last):
        return END
    return "resolve_conflicts"


def _nothing_can_improve(state: NegotiationState, last: RoundRecord) -> bool:
    """The main plan is the best that a full search could find.

    If nobody objected to it and there is still no consensus, more rounds would repeat it.
    """
    return (
        bool(state["suggestions"])
        and not any(r.problem for r in last.reviews)
        and not _objected(state) & set(last.plans[0].activity_ids)
    )


def share(result: AgentResult) -> SharedProposal:
    """Keep only what the group may see. Reasons stay private: they may quote memories."""
    choices = result.proposal.choices if result.proposal else []
    return SharedProposal(
        user_id=result.user_id,
        problem=result.problem,
        choices=[
            SharedChoice(
                destination_id=c.destination_id,
                activities=[
                    SharedActivity(activity_id=a.activity_id, flexible=a.flexible)
                    for a in c.activities
                ],
            )
            for c in choices
        ],
    )


def stream_negotiation(
    llm: StructuredLLM,
    catalogue: Catalogue,
    tasks: list[AgentTask],
    group_budget: Decimal | None,
    priorities: Priorities,
    max_rounds: int,
    max_concurrency: int,
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Run the negotiation, yielding (step name, update) after every step."""
    if not tasks:
        raise ValueError("A negotiation needs at least one member")
    initial: NegotiationState = {
        "tasks": tasks,
        "group_budget": group_budget,
        "priorities": priorities,
        "max_rounds": max_rounds,
        "proposals": [],
        "reviews": [],
        "rounds": [],
    }
    config = {
        "max_concurrency": max_concurrency,
        # LangGraph's own safety stop. Each round has 4 steps, plus 2 at the start.
        "recursion_limit": 4 * max_rounds + 5,
    }
    graph = build_negotiation_graph(llm, catalogue)
    for update in graph.stream(initial, config=config, stream_mode="updates"):
        yield from update.items()


def best_plans(rounds: list[RoundRecord]) -> list[ScoredPlan]:
    """The agreed plan alone, or the best plan of up to 3 destinations without agreement."""
    if rounds and rounds[-1].consensus:
        return [rounds[-1].plans[0]]
    objected = {i for record in rounds for r in record.reviews for i in r.objections}
    return best_per_destination([p for record in rounds for p in record.plans], objected)


def _members(state: NegotiationState) -> Members:
    return {task.user_id: task.context for task in state["tasks"]}


def _objected(state: NegotiationState) -> set[str]:
    return {i for r in state["reviews"] for i in r.objections}
