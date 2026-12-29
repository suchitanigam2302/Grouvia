"""The negotiation workflow: propose, plan, review, and repeat until agreement or the limit."""

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Send

from app.agents.group_negotiator import suggest_plans
from app.agents.llm import LLMError, StructuredLLM
from app.agents.plan_review import review_plan
from app.algorithms.group_rules import Members, common_options, find_conflicts, rank_plans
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


def build_negotiation_graph(llm: StructuredLLM, catalogue: Catalogue) -> CompiledStateGraph:
    def find_options(state: NegotiationState) -> dict[str, Any]:
        members = _members(state)
        return {
            "options": common_options(catalogue, members, state["group_budget"]),
            "conflicts": find_conflicts(members),
            "round_number": 0,
        }

    def propose(task: AgentTask) -> dict[str, Any]:
        return {"proposals": [share(run_personal_agent(llm, catalogue, task))]}

    def negotiate(state: NegotiationState) -> dict[str, Any]:
        rounds = state["rounds"]
        plans = suggest_plans(
            llm,
            state["options"],
            _members(state),
            state["group_budget"],
            state["proposals"],
            state["conflicts"],
            rounds[-1] if rounds else None,
        )
        return {
            "plans": rank_plans(plans, _objected(state)),
            "round_number": state["round_number"] + 1,
        }

    def review(item: ReviewTask) -> dict[str, Any]:
        user_id = item.task.user_id
        try:
            result = review_plan(
                llm,
                user_id,
                item.task.context,
                item.plan,
                item.destination,
                item.proposals,
                item.round_number,
            )
        except LLMError as exc:
            result = MemberReview(user_id=user_id, round_number=item.round_number, problem=str(exc))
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

    graph = StateGraph(NegotiationState)
    for node in (find_options, propose, negotiate, review, close_round):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "find_options")
    graph.add_conditional_edges("find_options", _start_proposals, ["propose", END])
    graph.add_edge("propose", "negotiate")
    graph.add_conditional_edges("negotiate", _start_reviews, ["review", "close_round"])
    graph.add_edge("review", "close_round")
    graph.add_conditional_edges("close_round", _continue_or_stop, ["negotiate", END])
    return graph.compile()


def _start_proposals(state: NegotiationState) -> list[Send] | str:
    if not state["options"]:
        return END  # nothing suits everyone, so do not spend LLM calls
    return [Send("propose", task) for task in state["tasks"]]


def _start_reviews(state: NegotiationState) -> list[Send] | str:
    if not state["plans"]:
        return "close_round"
    plan = state["plans"][0]
    destination = next(d for d in state["options"] if d.id == plan.destination_id)
    return [
        Send(
            "review",
            ReviewTask(
                task=task,
                plan=plan,
                destination=destination,
                proposals=state["proposals"],
                round_number=state["round_number"],
            ),
        )
        for task in state["tasks"]
    ]


def _continue_or_stop(state: NegotiationState) -> str:
    if state["rounds"][-1].consensus or state["round_number"] >= state["max_rounds"]:
        return END
    return "negotiate"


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
    max_rounds: int,
    max_concurrency: int,
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Run the negotiation, yielding (step name, update) after every step."""
    if not tasks:
        raise ValueError("A negotiation needs at least one member")
    initial: NegotiationState = {
        "tasks": tasks,
        "group_budget": group_budget,
        "max_rounds": max_rounds,
        "proposals": [],
        "reviews": [],
        "rounds": [],
    }
    config = {
        "max_concurrency": max_concurrency,
        # LangGraph's own safety stop. Each round has 3 steps, plus 2 at the start.
        "recursion_limit": 3 * max_rounds + 5,
    }
    graph = build_negotiation_graph(llm, catalogue)
    for update in graph.stream(initial, config=config, stream_mode="updates"):
        yield from update.items()


def best_plans(rounds: list[RoundRecord], limit: int = 3) -> list[ScoredPlan]:
    """The agreed plan alone, or the best different plans when there was no agreement."""
    if rounds and rounds[-1].consensus:
        return [rounds[-1].plans[0]]
    objected = {i for record in rounds for r in record.reviews for i in r.objections}
    unique = {
        (p.destination_id, frozenset(p.activity_ids)): p for record in rounds for p in record.plans
    }
    return rank_plans(list(unique.values()), objected)[:limit]


def _members(state: NegotiationState) -> Members:
    return {task.user_id: task.context for task in state["tasks"]}


def _objected(state: NegotiationState) -> set[str]:
    return {i for r in state["reviews"] for i in r.objections}
