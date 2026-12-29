import pytest
from sqlalchemy import select

from app.agents.llm import get_embedder, get_llm
from app.agents.personal_agent import propose_trip
from app.agents.reflection import reflect_on_trip
from app.catalogue import get_catalogue
from app.models import AgentMemory
from app.schemas.group import GroupCreate, GroupMemberAdd
from app.services.errors import NotFoundError
from app.services.groups import add_member, create_group
from app.services.memories import (
    add_memories,
    forget,
    list_memories,
    list_shared_memories,
    recall,
    remember,
    set_shared,
)
from tests.helpers import FakeEmbedder, FakeLLM, choice, member, pref

EMBEDDER = FakeEmbedder()


def texts(memories):
    return [m.content for m in memories]


def test_agent_prompt_includes_memories():
    llm = FakeLLM({"choices": [choice("hampi", "hampi-matanga").model_dump()]})
    context = member().model_copy(update={"memories": ["Goa felt rushed"]})

    propose_trip(llm, get_catalogue(), context)

    assert "Goa felt rushed" in llm.prompts[0]


def proposal_with_conflict(*activities):
    return {
        "memory_conflicts": [{"memory": "Seasick on a boat", "activity_ids": ["hampi-coracle"]}],
        "choices": [choice("hampi", *activities).model_dump()],
    }


def test_agent_must_respect_its_own_memory_conflicts():
    llm = FakeLLM(
        proposal_with_conflict("hampi-coracle", "hampi-matanga"),
        proposal_with_conflict("hampi-matanga"),
    )

    proposal = propose_trip(llm, get_catalogue(), member())

    assert [a.activity_id for a in proposal.choices[0].activities] == ["hampi-matanga"]
    assert "memory_conflicts" in llm.prompts[1].split("Fix these problems")[1]


def test_hard_requirement_wins_over_a_bad_memory():
    answer = proposal_with_conflict("hampi-coracle")
    who = member(pref("activity", "relaxation", hard=True))

    assert propose_trip(FakeLLM(answer), get_catalogue(), who).choices


def test_empty_feedback_does_not_call_the_llm():
    assert reflect_on_trip(FakeLLM(), "Goa", "  ") == []


@pytest.fixture
def people(db, make_user):
    """Asha and Ravi share a group. The outsider does not."""
    asha, ravi, outsider = make_user("asha"), make_user("ravi"), make_user("outsider")
    group = create_group(db, asha.id, GroupCreate(name="Friends"))
    add_member(db, group.id, asha.id, GroupMemberAdd(email=ravi.email))
    return asha, ravi, outsider, group


@pytest.mark.integration
def test_recall_returns_the_closest_memories_first(db, people):
    asha = people[0]
    remember(db, EMBEDDER, asha.id, ["Goa felt rushed", "Hampi sunrise was great", "Spicy food"])

    assert texts(recall(db, EMBEDDER, asha.id, ["sunrise in Hampi"], limit=1)) == [
        "Hampi sunrise was great"
    ]
    both = recall(db, EMBEDDER, asha.id, ["sunrise in Hampi", "Goa"], limit=2)
    assert set(texts(both)) == {"Goa felt rushed", "Hampi sunrise was great"}


@pytest.mark.integration
def test_recall_never_returns_another_members_memory(db, people):
    asha, ravi, _, _ = people
    remember(db, EMBEDDER, asha.id, ["Goa felt rushed"])
    remember(db, EMBEDDER, ravi.id, ["Loved the Jaipur forts"])

    # Asha's memory matches perfectly, and Ravi is in her group, but it is still not his.
    assert texts(recall(db, EMBEDDER, ravi.id, ["Goa felt rushed"])) == ["Loved the Jaipur forts"]


@pytest.mark.integration
def test_member_cannot_share_or_delete_another_members_memory(db, people):
    asha, ravi, _, _ = people
    memory_id = remember(db, EMBEDDER, asha.id, ["Goa felt rushed"])[0].id

    with pytest.raises(NotFoundError):
        set_shared(db, ravi.id, memory_id, True)
    with pytest.raises(NotFoundError):
        forget(db, ravi.id, memory_id)

    assert [m.is_shared for m in list_memories(db, asha.id)] == [False]


@pytest.mark.integration
def test_only_shared_memories_reach_the_group_and_sharing_can_be_undone(db, people):
    asha, ravi, outsider, group = people
    shared, _private = remember(db, EMBEDDER, asha.id, ["Goa felt rushed", "Private note"])

    set_shared(db, asha.id, shared.id, True)
    found = list_shared_memories(db, group.id, ravi.id)
    assert [(m.content, owner) for m, owner in found] == [("Goa felt rushed", asha.id)]
    with pytest.raises(NotFoundError):
        list_shared_memories(db, group.id, outsider.id)

    set_shared(db, asha.id, shared.id, False)
    assert list_shared_memories(db, group.id, ravi.id) == []


@pytest.mark.integration
def test_repeated_and_blank_memories_are_skipped(db, people):
    asha = people[0]
    remember(db, EMBEDDER, asha.id, ["Goa felt rushed"])

    assert remember(db, EMBEDDER, asha.id, ["goa felt RUSHED", " ", "New", "New"]) != []
    assert texts(list_memories(db, asha.id)) == ["Goa felt rushed", "New"]


@pytest.mark.integration
def test_forgotten_memory_is_deleted(db, people):
    asha = people[0]
    memory = remember(db, EMBEDDER, asha.id, ["Goa felt rushed"])[0]

    forget(db, asha.id, memory.id)

    assert db.scalars(select(AgentMemory)).all() == []


@pytest.mark.integration
def test_context_receives_only_the_members_memories(db, people):
    asha, ravi, _, _ = people
    remember(db, EMBEDDER, asha.id, ["Goa felt rushed"])

    def memories_for(user):
        return add_memories(db, EMBEDDER, get_catalogue(), user.id, member()).memories

    assert memories_for(asha) == ["Goa felt rushed"]
    assert memories_for(ravi) == []


@pytest.mark.live
def test_live_memory_is_found_by_meaning_not_by_words(db, people):
    asha = people[0]
    memories = ["Got seasick on the boat", "Loved the quiet sunrise trek", "Food was too spicy"]
    remember(db, get_embedder(), asha.id, memories)

    found = recall(db, get_embedder(), asha.id, ["Does this person enjoy sailing?"], limit=1)

    assert texts(found) == ["Got seasick on the boat"]


@pytest.mark.live
def test_live_agent_avoids_what_went_badly_before():
    context = member(pref("activity", "beach", weight=4)).model_copy(
        update={"memories": ["The boat cruise in Goa caused seasickness."]}
    )

    proposal = propose_trip(get_llm(), get_catalogue(), context)

    chosen = {a.activity_id for c in proposal.choices for a in c.activities}
    assert "goa-river-cruise" not in chosen


@pytest.mark.live
def test_live_reflection_splits_feedback_into_separate_memories():
    memories = reflect_on_trip(
        get_llm(), "Goa", "Baga beach was too crowded. I loved the spice farm lunch."
    )

    assert len(memories) >= 2
    assert any("crowd" in m.lower() for m in memories)
