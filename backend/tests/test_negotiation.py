import json
from datetime import date

import pytest
from sqlalchemy import select

from app.agents.llm import LLMError, get_llm
from app.catalogue import get_catalogue
from app.graph.negotiation_graph import best_plans, share, stream_negotiation
from app.graph.state import AgentResult, AgentTask
from app.models import AgentProposal, NegotiationRound, Trip
from app.schemas.group import GroupCreate, GroupMemberAdd
from app.schemas.plan import PlanDrafts, ReviewDraft
from app.schemas.proposal import PersonalProposal, PricedChoice, ProposalDraft
from app.schemas.trip import BudgetInput, TripCreate
from app.services.errors import ConflictError
from app.services.groups import add_member, create_group
from app.services.memories import remember
from app.services.negotiation import run_negotiation
from app.services.preferences import save_preference
from app.services.trips import create_trip, set_budget
from tests.helpers import FakeEmbedder, choice, member, pref

CATALOGUE = get_catalogue()
SEASICK = "The coracle made me seasick"


def plan(*activity_ids, destination="hampi"):
    return {"destination_id": destination, "activity_ids": activity_ids, "compromise": "Fair"}


class NegotiationLLM:
    """A fake that plays every role. `plans` holds the negotiator's answer for each round."""

    def __init__(self, plans, objections=(), fail_on=None):
        self.plans = list(plans)
        self.objections = objections  # activity IDs disliked by the member with a memory
        self.fail_on = fail_on
        self.negotiator_prompts = []
        self.calls = 0

    def generate(self, system, prompt, output_type):
        self.calls += 1
        if output_type is self.fail_on:
            raise LLMError("Gemini is busy")
        if output_type is ProposalDraft:
            return output_type(choices=[choice("hampi", "hampi-coracle")])
        if output_type is PlanDrafts:
            self.negotiator_prompts.append(prompt)
            return output_type(plans=self.plans.pop(0))
        memories = json.loads(prompt)["member"]["memories"]
        found = [{"memory": m, "activity_id": a} for m in memories for a in self.objections]
        return ReviewDraft(objections=found, requests=["invented"], gives_up=[])


def tasks():
    seasick = member(pref("activity", "nature")).model_copy(update={"memories": [SEASICK]})
    return [
        AgentTask(user_id=1, context=seasick),
        AgentTask(user_id=2, context=member(pref("activity", "nature"))),
    ]


def negotiate(llm, group=None, max_rounds=3):
    steps = stream_negotiation(llm, CATALOGUE, group or tasks(), None, max_rounds, 3)
    return [changes["rounds"][0] for step, changes in steps if step == "close_round"]


GOOD = plan("hampi-matanga", "hampi-cycling")
WITH_BOAT = plan("hampi-matanga", "hampi-coracle")


def test_stops_as_soon_as_there_is_consensus():
    rounds = negotiate(NegotiationLLM([[GOOD], [GOOD]]))

    assert [r.consensus for r in rounds] == [True]
    assert best_plans(rounds) == [rounds[0].plans[0]]


def test_objection_starts_another_round_with_the_reason_visible_to_the_negotiator():
    llm = NegotiationLLM([[WITH_BOAT], [GOOD]], objections=["hampi-coracle"])

    rounds = negotiate(llm)

    assert [r.consensus for r in rounds] == [False, True]
    assert rounds[0].reviews[0].objections == ["hampi-coracle"]
    previous = json.loads(llm.negotiator_prompts[1])["previous_round"]
    assert previous["reviews"][0]["objections"] == ["hampi-coracle"]


def test_never_runs_more_than_the_maximum_rounds():
    llm = NegotiationLLM([[WITH_BOAT]] * 5, objections=["hampi-coracle"])

    rounds = negotiate(llm, max_rounds=3)

    assert [r.consensus for r in rounds] == [False, False, False]
    assert len(best_plans(rounds)) == 1  # the same plan three times is one alternative


def test_without_agreement_plans_without_objections_come_first():
    beach_lover = member(pref("activity", "beach", weight=5))
    group = [*tasks(), AgentTask(user_id=3, context=beach_lover)]  # Hampi has no beach
    llm = NegotiationLLM([[WITH_BOAT], [GOOD]], objections=["hampi-coracle"])

    plans = best_plans(negotiate(llm, group, max_rounds=2))

    assert [p.activity_ids for p in plans] == [
        list(GOOD["activity_ids"]),
        list(WITH_BOAT["activity_ids"]),
    ]


def test_python_picks_the_best_of_several_plans():
    weak = plan("hampi-virupaksha")  # no nature activity

    rounds = negotiate(NegotiationLLM([[weak, GOOD]]))

    assert "hampi-cycling" in rounds[0].plans[0].activity_ids


def test_invalid_plans_in_every_attempt_do_not_crash_the_negotiation():
    invented = plan("louvre", destination="paris")

    rounds = negotiate(NegotiationLLM([[invented], [invented], [GOOD]]))

    assert [(len(r.plans), r.consensus) for r in rounds] == [(0, False), (1, True)]


def test_failed_review_prevents_consensus():
    rounds = negotiate(NegotiationLLM([[GOOD]], fail_on=ReviewDraft), max_rounds=1)

    assert not rounds[0].consensus
    assert rounds[0].reviews[0].problem == "Gemini is busy"


def test_impossible_group_stops_without_calling_the_llm():
    llm = NegotiationLLM([])
    group = [
        AgentTask(user_id=1, context=member(pref("destination", "goa", hard=True))),
        AgentTask(user_id=2, context=member(pref("destination", "goa", "dislike", hard=True))),
    ]

    assert negotiate(llm, group) == []
    assert llm.calls == 0


def test_shared_messages_never_contain_memories_or_reasons():
    llm = NegotiationLLM([[WITH_BOAT], [GOOD]], objections=["hampi-coracle"])

    rounds = negotiate(llm)

    assert all(SEASICK not in prompt for prompt in llm.negotiator_prompts)
    assert all(SEASICK not in record.model_dump_json() for record in rounds)

    private = PricedChoice(**choice("hampi", "hampi-matanga").model_dump(), estimated_cost=1)
    private.reason = private.activities[0].reason = SEASICK
    proposal = PersonalProposal(choices=[private], unverified_constraints=[])
    assert SEASICK not in share(AgentResult(user_id=1, proposal=proposal)).model_dump_json()


def test_objection_without_a_real_memory_is_ignored():
    class InventingLLM(NegotiationLLM):
        def generate(self, system, prompt, output_type):
            if output_type is ReviewDraft:
                made_up = {"memory": "Made up", "activity_id": "hampi-matanga"}
                return ReviewDraft(objections=[made_up], requests=[], gives_up=[])
            return super().generate(system, prompt, output_type)

    assert negotiate(InventingLLM([[GOOD]]))[0].consensus


@pytest.fixture
def saved_trip(db, make_user):
    asha, ravi = make_user("asha"), make_user("ravi")
    group = create_group(db, asha.id, GroupCreate(name="Friends"))
    add_member(db, group.id, asha.id, GroupMemberAdd(email=ravi.email))
    dates = {"start_date": date(2027, 1, 1), "end_date": date(2027, 1, 4)}
    trip = create_trip(db, group.id, asha.id, TripCreate(title="Trip", **dates))
    for user in (asha, ravi):
        set_budget(db, trip.id, user.id, BudgetInput(amount=20000))
        save_preference(db, user.id, pref("activity", "nature"))
    remember(db, FakeEmbedder(), asha.id, [SEASICK])
    return asha, trip


def run(db, llm, trip, user):
    return run_negotiation(db, llm, FakeEmbedder(), CATALOGUE, trip.id, user.id, 3, 1)


@pytest.mark.integration
def test_every_round_is_saved_without_private_text(db, saved_trip):
    asha, trip = saved_trip

    result = run(
        db, NegotiationLLM([[WITH_BOAT], [GOOD]], objections=["hampi-coracle"]), trip, asha
    )

    rows = db.scalars(select(NegotiationRound).order_by(NegotiationRound.round_number)).all()
    assert [(r.run_number, r.round_number, r.status) for r in rows] == [
        (1, 1, "no_consensus"),
        (1, 2, "consensus"),
    ]
    assert result.consensus
    assert float(rows[1].group_score) == result.plans[0].group_score
    saved = db.scalars(select(AgentProposal).order_by(AgentProposal.id)).all()
    assert [sorted(p.content) for p in saved] == [["proposal", "review"]] * 2 + [["review"]] * 2
    assert SEASICK not in json.dumps([p.content for p in saved] + [r.plans for r in rows])
    assert db.get(Trip, trip.id).status == "planning"


@pytest.mark.integration
def test_second_run_gets_a_new_run_number(db, saved_trip):
    asha, trip = saved_trip

    run(db, NegotiationLLM([[GOOD]]), trip, asha)
    run(db, NegotiationLLM([[GOOD]]), trip, asha)

    assert db.scalars(select(NegotiationRound.run_number)).all() == [1, 2]


@pytest.mark.integration
def test_failure_is_recorded_and_the_trip_can_be_retried(db, saved_trip):
    asha, trip = saved_trip

    with pytest.raises(LLMError):
        run(db, NegotiationLLM([], fail_on=PlanDrafts), trip, asha)

    assert db.scalars(select(NegotiationRound.status)).all() == ["failed"]
    assert db.scalar(select(Trip.status)) == "failed"
    assert run(db, NegotiationLLM([[GOOD]]), trip, asha).consensus


@pytest.mark.integration
def test_two_runs_cannot_happen_at_once(db, saved_trip):
    asha, trip = saved_trip
    trip.status = "negotiating"
    db.commit()

    with pytest.raises(ConflictError):
        run(db, NegotiationLLM([[GOOD]]), trip, asha)


@pytest.mark.live
def test_live_negotiation_ends_with_valid_plans():
    group = [
        AgentTask(user_id=1, context=member(pref("activity", "trekking", weight=5))),
        AgentTask(user_id=2, context=member(pref("activity", "heritage", weight=5))),
    ]

    rounds = negotiate(get_llm(), group, max_rounds=2)

    assert best_plans(rounds)
