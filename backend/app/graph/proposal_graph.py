"""Runs one Personal Travel Agent per member, in parallel."""

import logging
from collections.abc import Iterator

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Send

from app.agents.llm import UNAVAILABLE_MESSAGE, LLMError, StructuredLLM
from app.agents.personal_agent import InvalidProposalError, NoFeasibleOptionError, propose_trip
from app.catalogue import Catalogue
from app.graph.state import AgentResult, AgentTask, ProposalState

logger = logging.getLogger(__name__)


def build_proposal_graph(llm: StructuredLLM, catalogue: Catalogue) -> CompiledStateGraph:
    def personal_agent(task: AgentTask) -> dict[str, list[AgentResult]]:
        return {"results": [run_personal_agent(llm, catalogue, task)]}

    graph = StateGraph(ProposalState)
    graph.add_node("personal_agent", personal_agent)
    graph.add_conditional_edges(START, start_agents, ["personal_agent"])
    graph.add_edge("personal_agent", END)
    return graph.compile()


def run_personal_agent(llm: StructuredLLM, catalogue: Catalogue, task: AgentTask) -> AgentResult:
    try:
        proposal = propose_trip(llm, catalogue, task.context)
        return AgentResult(user_id=task.user_id, proposal=proposal)
    # One member's expected problem must not cancel the other agents.
    except NoFeasibleOptionError as exc:
        return AgentResult(user_id=task.user_id, problem=str(exc))
    except (InvalidProposalError, LLMError) as exc:
        logger.warning("Agent of user %s failed: %s", task.user_id, exc)
        return AgentResult(user_id=task.user_id, problem=UNAVAILABLE_MESSAGE)


def start_agents(state: ProposalState) -> list[Send]:
    """One Send per member, so the group's size decides how many agents run."""
    return [Send("personal_agent", task) for task in state["tasks"]]


def collect_proposals(
    llm: StructuredLLM, catalogue: Catalogue, tasks: list[AgentTask], max_concurrency: int
) -> list[AgentResult]:
    """Run every agent and return the results in the same order as the tasks."""
    if not tasks:
        return []
    state = build_proposal_graph(llm, catalogue).invoke(
        {"tasks": tasks, "results": []}, config={"max_concurrency": max_concurrency}
    )
    return state["results"]


def stream_proposals(
    llm: StructuredLLM, catalogue: Catalogue, tasks: list[AgentTask], max_concurrency: int
) -> Iterator[AgentResult]:
    """Like collect_proposals, but yields each result as soon as its agent finishes."""
    if not tasks:
        return
    updates = build_proposal_graph(llm, catalogue).stream(
        {"tasks": tasks, "results": []},
        config={"max_concurrency": max_concurrency},
        stream_mode="updates",
    )
    for update in updates:
        yield from update["personal_agent"]["results"]
