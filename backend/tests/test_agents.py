import pytest

from app.agents.llm import get_llm
from app.agents.personal_agent import InvalidProposalError, NoFeasibleOptionError, propose_trip
from app.agents.preference_analyzer import analyze_preferences
from app.algorithms.proposal_rules import allowed_destinations, find_problems
from app.catalogue import get_catalogue
from tests.helpers import FakeLLM, choice, member, pref

CATALOGUE = get_catalogue()
GOOD = choice("hampi", "hampi-matanga")
INVENTED = choice("paris", "louvre")


def draft(*choices):
    return {"choices": [c.model_dump() for c in choices]}


def test_valid_proposal_is_priced_by_python():
    llm = FakeLLM(draft(GOOD))

    proposal = propose_trip(llm, CATALOGUE, member())

    assert proposal.choices[0].estimated_cost == 5700
    assert len(llm.prompts) == 1


def test_agent_gets_the_problems_and_corrects_itself():
    llm = FakeLLM(draft(INVENTED), draft(GOOD))

    proposal = propose_trip(llm, CATALOGUE, member())

    assert [c.destination_id for c in proposal.choices] == ["hampi"]
    assert "'paris' is not in the allowed list" in llm.prompts[1]


def test_valid_choices_survive_when_another_choice_stays_invalid():
    llm = FakeLLM(draft(GOOD, INVENTED), draft(GOOD, INVENTED))

    assert len(propose_trip(llm, CATALOGUE, member()).choices) == 1


def test_agent_gives_up_after_two_invalid_answers():
    llm = FakeLLM(draft(INVENTED), draft(INVENTED))

    with pytest.raises(InvalidProposalError):
        propose_trip(llm, CATALOGUE, member())
    assert len(llm.prompts) == 2


def test_impossible_budget_does_not_call_the_llm():
    llm = FakeLLM()

    with pytest.raises(NoFeasibleOptionError):
        propose_trip(llm, CATALOGUE, member(budget=100))
    assert llm.prompts == []


def test_analyzer_keeps_unknown_values_as_free_text_and_removes_duplicates():
    def item(category, value):
        return {
            "category": category,
            "value": value,
            "sentiment": "like",
            "weight": 3,
            "is_hard": False,
        }

    llm = FakeLLM(
        {
            "preferences": [
                item("activity", "trekking"),
                item("activity", "trekking"),
                item("destination", "paris"),
            ]
        }
    )

    found = analyze_preferences(llm, "I like trekking and Paris")

    assert [(p.category, p.value) for p in found] == [("activity", "trekking"), ("other", "paris")]


def test_empty_message_does_not_call_the_llm():
    assert analyze_preferences(FakeLLM(), "  ") == []


@pytest.mark.live
def test_live_analyzer_separates_hard_and_soft():
    found = analyze_preferences(
        get_llm(), "I love trekking. I am strictly vegetarian. I'd rather avoid crowds."
    )
    by_value = {p.value: p for p in found}

    assert by_value["vegetarian"].is_hard
    assert not by_value["trekking"].is_hard
    assert by_value["crowded"].sentiment == "dislike"


@pytest.mark.live
def test_live_agent_makes_a_valid_proposal():
    who = member(pref("activity", "trekking", weight=5), pref("food", "vegetarian", hard=True))

    proposal = propose_trip(get_llm(), CATALOGUE, who)

    options = allowed_destinations(CATALOGUE, who)
    assert all(find_problems(c, options, who) == [] for c in proposal.choices)
