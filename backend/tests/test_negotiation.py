import json
from datetime import date

import pytest
from sqlalchemy import select

from app.agents.llm import UNAVAILABLE_MESSAGE, LLMError, get_llm
from app.agents.plan_review import review_plan
from app.algorithms import satisfaction
from app.algorithms.group_rules import score_plan
from app.catalogue import get_catalogue
from app.graph.itinerary_graph import NoFeasibleItineraryError
from app.graph.negotiation_graph import best_plans, share, stream_negotiation
from app.graph.state import AgentResult, AgentTask
from app.models import (
    AgentProposal,
    GroupMember,
    ItineraryApproval,
    ItineraryVersion,
    NegotiationRound,
    Trip,
)
from app.schemas.group import GroupCreate, GroupMemberAdd
from app.schemas.itinerary import ItineraryDraft
from app.schemas.plan import PlanDraft, PlanDrafts, ReviewDraft
from app.schemas.proposal import PersonalProposal, PricedChoice, ProposalDraft
from app.schemas.trip import BudgetInput, TripCreate
from app.services.errors import ConflictError, NotFoundError
from app.services.groups import add_member, create_group
from app.services.itineraries import get_latest_itinerary
from app.services.memories import remember
from app.services.negotiation import choose_alternative, load_priorities, run_negotiation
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
        if output_type is ItineraryDraft:
            activities = json.loads(prompt)["activities"]
            return output_type(
                items=[
                    {"day_number": day, "activity_id": a["activity_id"], "start_time": "09:00"}
                    for day, a in enumerate(activities, start=1)
                ]
            )
        memories = json.loads(prompt)["member"]["memories"]
        found = [{"memory": m, "activity_id": a} for m in memories for a in self.objections]
        return ReviewDraft(objections=found, requests=["invented"], gives_up=[])


def tasks():
    seasick = member(pref("activity", "nature")).model_copy(update={"memories": [SEASICK]})
    return [
        AgentTask(user_id=1, context=seasick),
        AgentTask(user_id=2, context=member(pref("activity", "nature"))),
    ]


def negotiate(llm, group=None, max_rounds=3, priorities=None):
    steps = stream_negotiation(
        llm, CATALOGUE, group or tasks(), None, priorities or {}, max_rounds, 3
    )
    return [changes["rounds"][0] for step, changes in steps if step == "close_round"]


GOOD = plan("hampi-matanga", "hampi-cycling")
WITH_BOAT = plan("hampi-matanga", "hampi-coracle")


@pytest.fixture
def no_agreement_possible(monkeypatch):
    monkeypatch.setattr(satisfaction, "MIN_MEMBER_SCORE", 101)


def test_stops_as_soon_as_there_is_consensus():
    rounds = negotiate(NegotiationLLM([[GOOD], [GOOD]]))

    assert [r.consensus for r in rounds] == [True]
    assert best_plans(rounds) == [rounds[0].plans[0]]


def test_objection_starts_another_round_without_that_activity():
    llm = NegotiationLLM([[WITH_BOAT], [WITH_BOAT]], objections=["hampi-coracle"])

    rounds = negotiate(llm)

    # The negotiator repeats its mistake, but the resolver's plan replaces it.
    assert [r.consensus for r in rounds] == [False, True]
    assert rounds[0].reviews[0].objections == ["hampi-coracle"]
    assert "hampi-coracle" not in rounds[1].plans[0].activity_ids
    second_prompt = json.loads(llm.negotiator_prompts[1])
    assert second_prompt["previous_round"]["reviews"][0]["objections"] == ["hampi-coracle"]
    assert second_prompt["suggestions"]


def test_every_alternative_is_reviewed_not_only_the_main_plan():
    llm = NegotiationLLM(
        [[GOOD, plan("udaipur-lake-pichola", destination="udaipur")]],
        objections=["udaipur-lake-pichola"],
    )

    rounds = negotiate(llm, max_rounds=1)

    assert rounds[0].reviews[0].objections == ["udaipur-lake-pichola"]
    assert rounds[0].consensus  # the objection is not about the main plan


def test_never_runs_more_than_the_maximum_rounds():
    class AlwaysObjecting(NegotiationLLM):
        """Objects to the first activity of the main plan, whatever it is."""

        def generate(self, system, prompt, output_type):
            if output_type is ReviewDraft:
                main_plan = json.loads(prompt)["plans"][0]
                self.objections = [main_plan["activities"][0]["activity_id"]]
            return super().generate(system, prompt, output_type)

    rounds = negotiate(AlwaysObjecting([[GOOD]] * 5), max_rounds=3)

    assert [r.consensus for r in rounds] == [False, False, False]


def test_stops_early_when_no_better_plan_exists(no_agreement_possible):
    rounds = negotiate(NegotiationLLM([[GOOD]] * 5), max_rounds=5)

    assert [r.consensus for r in rounds] == [False, False]


def test_later_rounds_are_never_worse_and_alternatives_differ(no_agreement_possible):
    rounds = negotiate(NegotiationLLM([[plan("hampi-virupaksha")], [GOOD]]))

    assert rounds[1].plans[0].group_score > rounds[0].plans[0].group_score
    destinations = [p.destination_id for p in best_plans(rounds)]
    assert len(destinations) == len(set(destinations)) == 3


def test_resolver_continues_when_the_negotiator_fails_in_a_later_round():
    class FailsLater(NegotiationLLM):
        def generate(self, system, prompt, output_type):
            if output_type is PlanDrafts and not self.plans:
                raise LLMError("Gemini is busy")
            return super().generate(system, prompt, output_type)

    rounds = negotiate(FailsLater([[WITH_BOAT]], objections=["hampi-coracle"]))

    assert rounds[-1].consensus


def test_python_picks_the_best_of_several_plans():
    weak = plan("hampi-virupaksha")  # no nature activity

    rounds = negotiate(NegotiationLLM([[weak, GOOD]]))

    assert "hampi-cycling" in rounds[0].plans[0].activity_ids


def test_resolver_rescues_a_round_without_valid_plans():
    invented = plan("louvre", destination="paris")

    rounds = negotiate(NegotiationLLM([[invented]] * 4))

    assert rounds[0].plans == []
    assert rounds[1].consensus


def test_failed_review_prevents_consensus():
    rounds = negotiate(NegotiationLLM([[GOOD]], fail_on=ReviewDraft), max_rounds=1)

    assert not rounds[0].consensus
    assert rounds[0].reviews[0].problem == UNAVAILABLE_MESSAGE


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


@pytest.mark.integration
def test_members_who_lost_out_before_get_priority(db, saved_trip):
    asha, trip = saved_trip
    ravi_id = db.scalar(select(GroupMember.user_id).where(GroupMember.user_id != asha.id))
    assert load_priorities(db, trip.group_id, [asha.id, ravi_id]) == {asha.id: 1, ravi_id: 1}

    def past_trip(year, trip_status, version_status, asha_score, ravi_score):
        past = Trip(
            group_id=trip.group_id,
            title="Past",
            start_date=date(year, 1, 1),
            end_date=date(year, 1, 3),
            status=trip_status,
        )
        db.add(past)
        db.flush()
        version = ItineraryVersion(
            trip_id=past.id,
            version_number=1,
            status=version_status,
            group_score=60,
            total_cost=1,
        )
        db.add(version)
        db.flush()
        for user_id, score in ((asha.id, asha_score), (ravi_id, ravi_score)):
            db.add(
                ItineraryApproval(version_id=version.id, user_id=user_id, satisfaction_score=score)
            )
        db.commit()

    past_trip(2025, "finalized", "approved", 40, 80)
    past_trip(2024, "finalized", "superseded", 100, 0)  # not the approved version
    past_trip(2023, "failed", "approved", 100, 0)  # the trip never happened

    # Asha was 20 points below the average of 60: 1 + 0.3 x 20/30
    assert load_priorities(db, trip.group_id, [asha.id, ravi_id]) == {asha.id: 1.2, ravi_id: 1}


@pytest.mark.integration
def test_impossible_trip_reports_what_blocks_it(db, saved_trip):
    asha, trip = saved_trip
    set_budget(db, trip.id, asha.id, BudgetInput(amount=100))

    result = run(db, NegotiationLLM([]), trip, asha)

    assert (result.plans, result.consensus) == ([], False)
    assert [(b.user_id, b.limit) for b in result.blockers] == [(asha.id, "budget")]
    assert db.scalar(select(Trip.status)) == "failed"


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
    assert db.get(Trip, trip.id).status == "awaiting_approval"


@pytest.mark.integration
def test_consensus_creates_an_itinerary_that_needs_everyones_approval(db, saved_trip):
    asha, trip = saved_trip

    result = run(db, NegotiationLLM([[GOOD]]), trip, asha)

    version, items = get_latest_itinerary(db, trip.id, asha.id)
    assert (version.id, version.version_number) == (result.version_id, 1)
    assert {i.activity_id for i in items} == set(GOOD["activity_ids"])
    assert version.total_cost == 2 * result.plans[0].cost_per_person
    approvals = db.scalars(select(ItineraryApproval)).all()
    assert [a.status for a in approvals] == ["pending", "pending"]
    assert {float(a.satisfaction_score) for a in approvals} == {
        s.satisfaction for s in result.plans[0].member_scores
    }


@pytest.mark.integration
def test_new_itinerary_replaces_the_old_proposal(db, saved_trip):
    asha, trip = saved_trip

    run(db, NegotiationLLM([[GOOD]]), trip, asha)
    run(db, NegotiationLLM([[GOOD]]), trip, asha)

    query = select(ItineraryVersion).order_by(ItineraryVersion.version_number)
    assert [(v.version_number, v.status) for v in db.scalars(query)] == [
        (1, "superseded"),
        (2, "proposed"),
    ]


@pytest.mark.integration
def test_group_can_choose_an_alternative_without_consensus(db, saved_trip, no_agreement_possible):
    asha, trip = saved_trip
    llm = NegotiationLLM([[GOOD], [GOOD]])
    result = run(db, llm, trip, asha)
    assert (result.consensus, result.version_id, trip.status) == (False, None, "planning")

    with pytest.raises(NotFoundError):
        choose_alternative(db, llm, CATALOGUE, trip.id, asha.id, 99)
    choose_alternative(db, llm, CATALOGUE, trip.id, asha.id, 1)

    _, items = get_latest_itinerary(db, trip.id, asha.id)
    assert {i.activity_id for i in items} == set(result.plans[1].activity_ids)
    assert trip.status == "awaiting_approval"


@pytest.mark.integration
def test_alternative_that_no_longer_fits_leaves_the_trip_usable(
    db, saved_trip, no_agreement_possible
):
    asha, trip = saved_trip
    llm = NegotiationLLM([[GOOD], [GOOD]])
    run(db, llm, trip, asha)
    set_budget(db, trip.id, asha.id, BudgetInput(amount=100))

    with pytest.raises(NoFeasibleItineraryError):
        choose_alternative(db, llm, CATALOGUE, trip.id, asha.id, 0)

    assert trip.status == "planning"


@pytest.mark.integration
def test_no_alternative_can_be_chosen_after_consensus(db, saved_trip):
    asha, trip = saved_trip
    llm = NegotiationLLM([[GOOD]])
    run(db, llm, trip, asha)

    with pytest.raises(ConflictError):
        choose_alternative(db, llm, CATALOGUE, trip.id, asha.id, 0)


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
def test_live_agent_objects_to_similar_activities_in_every_plan():
    who = member(pref("activity", "beach")).model_copy(
        update={"memories": ["The boat cruise in Goa made me seasick."]}
    )
    boats = {"goa": "goa-river-cruise", "udaipur": "udaipur-lake-pichola"}
    destinations = [d for d in CATALOGUE.destinations if d.id in boats]
    plans = [
        score_plan(
            PlanDraft(
                destination_id=d.id,
                activity_ids=[
                    boats[d.id],
                    next(a.id for a in d.activities if "heritage" in a.tags),
                ],
                compromise="",
            ),
            destinations,
            {1: who},
            {},
        )
        for d in destinations
    ]

    review = review_plan(get_llm(), 1, who, plans, destinations, [], 1)

    assert set(review.objections) == set(boats.values())


@pytest.mark.live
def test_live_negotiation_ends_with_valid_plans():
    group = [
        AgentTask(user_id=1, context=member(pref("activity", "trekking", weight=5))),
        AgentTask(user_id=2, context=member(pref("activity", "heritage", weight=5))),
    ]

    rounds = negotiate(get_llm(), group, max_rounds=2)

    assert best_plans(rounds)
