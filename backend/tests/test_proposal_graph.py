import json
import threading
import time
from datetime import date

import pytest

from app.agents.llm import UNAVAILABLE_MESSAGE, LLMError, get_llm
from app.catalogue import get_catalogue
from app.graph.proposal_graph import collect_proposals, stream_proposals
from app.graph.state import AgentTask
from app.schemas.group import GroupCreate, GroupMemberAdd
from app.schemas.trip import BudgetInput, TripCreate
from app.services.errors import ConflictError, NotFoundError
from app.services.groups import add_member, create_group
from app.services.memories import remember
from app.services.negotiation import prepare_agent_tasks
from app.services.preferences import save_preference
from app.services.trips import create_trip, set_budget
from tests.helpers import FakeEmbedder, choice, member, pref

CATALOGUE = get_catalogue()


class GroupLLM:
    """A thread-safe fake. Each member is recognised by a unique memory in the prompt."""

    def __init__(self, delays=None, failing=()):
        self.delays = delays or {}
        self.failing = failing
        self.prompts = {}
        self.running = self.peak = 0
        self.lock = threading.Lock()

    def generate(self, system, prompt, output_type):
        data = json.loads(prompt.split("\n")[1])
        user = data["memories"][0]
        with self.lock:
            self.prompts[user] = prompt
            self.running += 1
            self.peak = max(self.peak, self.running)
        time.sleep(self.delays.get(user, 0.02))
        with self.lock:
            self.running -= 1
        if user in self.failing:
            raise LLMError("Gemini is busy")
        return output_type(choices=[choice("hampi", "hampi-matanga")])


def make_tasks(count):
    return [
        AgentTask(user_id=i, context=member().model_copy(update={"memories": [f"secret-of-{i}"]}))
        for i in range(count)
    ]


@pytest.mark.parametrize("count", [0, 1, 3, 12])
def test_one_agent_runs_for_every_member(count):
    results = collect_proposals(GroupLLM(), CATALOGUE, make_tasks(count), 4)

    assert [r.user_id for r in results] == list(range(count))
    assert all(r.proposal for r in results)


def test_agents_run_in_parallel_but_never_above_the_limit():
    llm = GroupLLM(delays={f"secret-of-{i}": 0.1 for i in range(9)})

    collect_proposals(llm, CATALOGUE, make_tasks(9), 3)

    assert llm.peak == 3


def test_each_agent_sees_only_its_own_members_data():
    llm = GroupLLM()

    collect_proposals(llm, CATALOGUE, make_tasks(3), 3)

    for user, prompt in llm.prompts.items():
        others = set(llm.prompts) - {user}
        assert user in prompt
        assert not any(other in prompt for other in others)


def test_one_failing_agent_does_not_stop_the_others():
    tasks = make_tasks(3)
    tasks[2].context.budget = 100  # nothing is affordable
    llm = GroupLLM(failing=["secret-of-0"])

    results = collect_proposals(llm, CATALOGUE, tasks, 3)

    assert results[0].problem == UNAVAILABLE_MESSAGE
    assert results[1].proposal is not None
    assert "No destination fits" in results[2].problem


def test_results_keep_member_order_but_stream_in_finishing_order():
    delays = {"secret-of-0": 0.3, "secret-of-1": 0.01}

    collected = collect_proposals(GroupLLM(delays), CATALOGUE, make_tasks(2), 2)
    streamed = list(stream_proposals(GroupLLM(delays), CATALOGUE, make_tasks(2), 2))

    assert [r.user_id for r in collected] == [0, 1]
    assert [r.user_id for r in streamed] == [1, 0]


@pytest.fixture
def group_trip(db, make_user):
    asha, ravi = make_user("asha"), make_user("ravi")
    group = create_group(db, asha.id, GroupCreate(name="Friends"))
    add_member(db, group.id, asha.id, GroupMemberAdd(email=ravi.email))
    dates = {"start_date": date(2027, 1, 1), "end_date": date(2027, 1, 4)}
    return asha, ravi, create_trip(db, group.id, asha.id, TripCreate(title="Trip", **dates))


@pytest.mark.integration
def test_tasks_contain_each_members_own_data(db, group_trip):
    asha, ravi, trip = group_trip
    set_budget(db, trip.id, asha.id, BudgetInput(amount=9000))
    set_budget(db, trip.id, ravi.id, BudgetInput(amount=15000))
    save_preference(db, asha.id, pref("activity", "beach"))
    save_preference(db, ravi.id, pref("activity", "trekking"))
    remember(db, FakeEmbedder(), asha.id, ["Goa felt rushed"])

    tasks = prepare_agent_tasks(db, FakeEmbedder(), CATALOGUE, trip.id, ravi.id)

    summary = [
        (t.user_id, t.context.budget, [p.value for p in t.context.preferences], t.context.memories)
        for t in tasks
    ]
    assert summary == [
        (asha.id, 9000, ["beach"], ["Goa felt rushed"]),
        (ravi.id, 15000, ["trekking"], []),
    ]


@pytest.mark.integration
def test_members_without_a_budget_are_named(db, group_trip):
    asha, _, trip = group_trip
    set_budget(db, trip.id, asha.id, BudgetInput(amount=9000))

    with pytest.raises(ConflictError, match="budget: ravi$"):
        prepare_agent_tasks(db, FakeEmbedder(), CATALOGUE, trip.id, asha.id)


@pytest.mark.integration
def test_outsider_cannot_start_the_agents(db, group_trip, make_user):
    with pytest.raises(NotFoundError):
        prepare_agent_tasks(
            db, FakeEmbedder(), CATALOGUE, group_trip[2].id, make_user("outsider").id
        )


@pytest.mark.live
def test_live_agents_propose_for_a_whole_group():
    contexts = [member(pref("activity", tag, weight=5)) for tag in ("beach", "trekking")]
    tasks = [AgentTask(user_id=i, context=c) for i, c in enumerate(contexts)]

    results = collect_proposals(get_llm(), CATALOGUE, tasks, 2)

    assert all(r.proposal for r in results), [r.problem for r in results]
