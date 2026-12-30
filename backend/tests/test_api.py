"""The API over HTTP. Gemini is replaced by fakes, PostgreSQL is real."""

from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient

from app.agents.llm import LLMError, get_embedder, get_llm
from app.agents.preference_analyzer import ExtractedPreferences
from app.agents.reflection import Reflection
from app.algorithms import satisfaction
from app.api.deps import get_session_factory
from app.core.email import get_mailer
from app.db.session import get_db
from app.main import app
from app.models import NegotiationRound, Trip
from app.services.negotiation import recover_interrupted_negotiations
from tests.helpers import FakeEmbedder
from tests.test_negotiation import NegotiationLLM, plan

pytestmark = pytest.mark.integration

PUBLIC = {"/health", "/health/db", "/catalogue", "/auth/options", "/invitations/preview"} | {
    f"/auth/{name}" for name in ("register", "login", "google", "forgot-password", "reset-password")
}
DATES = {"start_date": "2027-01-01", "end_date": "2027-01-04"}
NATURE = {"category": "activity", "value": "nature", "sentiment": "like"}


def extracted(value, category="activity", sentiment="like", weight=3):
    """A preference as the LLM reads it from free text."""
    return {
        "category": category,
        "value": value,
        "sentiment": sentiment,
        "weight": weight,
        "is_hard": False,
    }


class ApiLLM(NegotiationLLM):
    """Suggests the same Hampi plan forever and understands one kind of feedback."""

    def __init__(self):
        super().__init__([[plan("hampi-matanga", "hampi-cycling")]] * 20)
        self.feedback = [extracted("wildlife", weight=5)]

    def generate(self, system, prompt, output_type):
        if output_type is ExtractedPreferences:
            return output_type(preferences=self.feedback)
        if output_type is Reflection:
            return output_type(memories=["Hampi was wonderful"])
        return super().generate(system, prompt, output_type)


@pytest.fixture
def llm():
    return ApiLLM()


@pytest.fixture
def client(db, llm):
    app.dependency_overrides |= {
        get_db: lambda: db,
        get_session_factory: lambda: lambda: nullcontext(db),
        get_llm: lambda: llm,
        get_embedder: FakeEmbedder,
        get_mailer: lambda: None,  # never send real emails
    }
    # Not used as a context manager, so the startup code does not touch the real database.
    yield TestClient(app)
    app.dependency_overrides.clear()


class Member:
    """A logged-in user who talks to the API."""

    def __init__(self, client, name):
        self.client, self.email = client, f"{name}@example.com"
        data = {"name": name, "email": self.email, "password": "password123"}
        self.id = client.post("/auth/register", json=data).json()["id"]
        form = {"username": self.email, "password": "password123"}
        token = client.post("/auth/login", data=form).json()["access_token"]
        self.headers = {"Authorization": f"Bearer {token}"}

    def __call__(self, method, path, json=None, expect=None):
        response = self.client.request(method, path, json=json, headers=self.headers)
        if expect is None:
            assert response.is_success, response.text
        else:
            assert response.status_code == expect, response.text
        return response.json() if response.content else None


@pytest.fixture
def asha(client):
    return Member(client, "asha")


@pytest.fixture
def ravi(client):
    return Member(client, "ravi")


@pytest.fixture
def trip(asha, ravi):
    """A trip that is ready to negotiate. Returns its path."""
    group = asha("POST", "/groups", {"name": "Friends"})
    asha("POST", f"/groups/{group['id']}/members", {"email": ravi.email})
    created = asha("POST", f"/groups/{group['id']}/trips", {"title": "Winter", **DATES})
    path = f"/trips/{created['id']}"
    for member in (asha, ravi):
        member("PUT", f"{path}/budget", {"amount": 20000})
        member("PUT", "/me/preferences", [NATURE])
    return path


def decide(member, trip, expect=None, **decision):
    version = member("GET", f"{trip}/itinerary")["version_id"]
    data = {"version_id": version, "approved": False} | decision
    return member("POST", f"{trip}/itinerary/decision", data, expect)


def test_every_private_route_needs_a_login(client):
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            if path not in PUBLIC:
                url = path.replace("{", "").replace("}", "")
                assert client.request(method, url).status_code == 401, (method, path)
                checked += 1
    assert checked > 20


def test_login_errors_do_not_reveal_which_emails_exist(client, asha):
    wrong_password = client.post(
        "/auth/login", data={"username": asha.email, "password": "wrong-password"}
    )
    unknown_email = client.post(
        "/auth/login", data={"username": "nobody@example.com", "password": "password123"}
    )

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_email_is_not_case_sensitive_and_passwords_are_never_returned(client, asha):
    form = {"username": "ASHA@example.com", "password": "password123"}

    assert client.post("/auth/login", data=form).status_code == 200
    assert set(asha("GET", "/auth/me")) == {"id", "name", "email"}


def test_business_errors_have_the_right_status_codes(client, asha, ravi):
    group = asha("POST", "/groups", {"name": "Friends"})["id"]
    asha("POST", f"/groups/{group}/members", {"email": ravi.email})

    duplicate = {"name": "Asha", "email": asha.email, "password": "password123"}
    assert client.post("/auth/register", json=duplicate).status_code == 409
    asha("POST", f"/groups/{group}/members", {"email": ravi.email}, expect=409)
    asha("POST", f"/groups/{group}/members", {"email": "nobody@example.com"}, expect=404)
    ravi("POST", f"/groups/{group}/members", {"email": asha.email}, expect=403)
    asha("POST", "/groups", {"name": " "}, expect=422)


def test_outsiders_see_nothing_of_a_trip(client, trip):
    outsider = Member(client, "outsider")

    for path in ("", "/members", "/budget", "/negotiation", "/itinerary"):
        outsider("GET", trip + path, expect=404)
    outsider("POST", f"{trip}/negotiation", expect=404)
    outsider("PUT", f"{trip}/budget", {"amount": 1}, expect=404)
    outsider("POST", f"{trip}/reflection", {"text": "Nice"}, expect=404)


def test_group_sees_preferences_but_not_budget_amounts(asha, ravi, trip):
    nuts = {"category": "other", "value": "peanuts", "sentiment": "dislike", "is_hard": True}
    asha("PUT", "/me/preferences", [nuts])

    members = ravi("GET", f"{trip}/members")

    assert [m["name"] for m in members] == ["asha", "ravi"]
    assert members[0]["has_budget"] is True
    assert members[0]["check_yourself"] == ["dislike: peanuts"]
    assert "20000" not in str(members)
    assert float(ravi("GET", f"{trip}/budget")["amount"]) == 20000


def test_analyzed_preferences_are_not_saved_without_confirmation(asha):
    drafts = asha("POST", "/me/preferences/analyze", {"text": "I love animals"})

    assert [d["value"] for d in drafts] == ["wildlife"]
    assert asha("GET", "/me/preferences") == []


def test_negotiation_runs_in_the_background_and_can_be_followed(asha, ravi, trip):
    started = asha("POST", f"{trip}/negotiation", expect=202)
    assert started["trip_status"] == "negotiating"

    progress = ravi("GET", f"{trip}/negotiation")

    assert progress["trip_status"] == "awaiting_approval"
    assert [r["status"] for r in progress["rounds"]] == ["consensus"]
    agents = progress["rounds"][0]["agents"]
    assert [a["user_id"] for a in agents] == [asha.id, ravi.id]
    assert all(a["proposal"] and a["review"] for a in agents)


def test_trip_is_finalized_only_after_everyone_approves(asha, ravi, trip):
    asha("POST", f"{trip}/negotiation")

    assert decide(asha, trip, approved=True)["outcome"] == "waiting"
    assert asha("GET", trip)["status"] == "awaiting_approval"
    assert decide(ravi, trip, approved=True)["outcome"] == "finalized"

    assert asha("GET", trip)["status"] == "finalized"
    decide(ravi, trip, approved=True, expect=409)
    asha("POST", f"{trip}/negotiation", expect=409)
    asha("PUT", f"{trip}/budget", {"amount": 1}, expect=409)


def test_change_request_starts_a_new_negotiation_that_respects_it(asha, ravi, trip):
    asha("POST", f"{trip}/negotiation")
    decide(asha, trip, approved=True)

    result = decide(
        ravi, trip, feedback="More animals please", rejected_activities=["hampi-cycling"]
    )

    assert result == {"outcome": "changes_needed", "negotiation_started": True}
    itinerary = ravi("GET", f"{trip}/itinerary")
    assert itinerary["version_number"] == 2
    assert "hampi-cycling" not in [i["activity_id"] for i in itinerary["items"]]
    # Asha approved version 1, which does not count for version 2.
    assert [a["status"] for a in itinerary["approvals"]] == ["pending", "pending"]
    # The feedback became a preference for this trip only.
    trip_id = trip.split("/")[-1]
    for_trip = ravi("GET", f"/me/preferences?trip_id={trip_id}")
    assert [p["value"] for p in for_trip if p["trip_id"]] == ["wildlife"]
    assert [p["value"] for p in ravi("GET", "/me/preferences")] == ["nature"]


def test_feedback_strengthens_preferences_but_never_weakens_a_must(asha, ravi, trip, llm):
    diet = {"category": "food", "value": "vegetarian", "sentiment": "like", "weight": 5}
    pace = {"category": "pace", "value": "relaxed", "sentiment": "like"}
    ravi("PUT", "/me/preferences", [diet | {"is_hard": True}, pace | {"is_hard": True}])
    asha("POST", f"{trip}/negotiation")
    decide(asha, trip, approved=True)
    llm.feedback = [
        extracted("nature"),  # Ravi already likes nature with weight 3
        extracted("vegetarian", "food"),
        extracted("packed", "pace"),
    ]

    decide(ravi, trip, feedback="More nature and tasty vegetarian food, and a fuller schedule")

    trip_id = trip.split("/")[-1]
    saved = {p["value"]: p for p in ravi("GET", f"/me/preferences?trip_id={trip_id}")}
    trip_only = {value: p for value, p in saved.items() if p["trip_id"]}
    assert set(trip_only) == {"nature", "vegetarian"}
    assert trip_only["nature"]["weight"] == 4
    assert trip_only["vegetarian"]["is_hard"]


def test_new_negotiation_waits_until_everyone_has_answered(asha, ravi, trip):
    asha("POST", f"{trip}/negotiation")

    first = decide(asha, trip, feedback="More animals please")

    assert first == {"outcome": "waiting", "negotiation_started": False}


def test_unclear_or_outdated_decisions_are_rejected(asha, ravi, trip):
    asha("POST", f"{trip}/negotiation")
    old_version = asha("GET", f"{trip}/itinerary")["version_id"]

    decide(asha, trip, expect=422)  # no feedback
    decide(asha, trip, approved=True, feedback="But change it", expect=422)
    decide(asha, trip, rejected_activities=["goa-scuba"], expect=404)

    asha("POST", f"{trip}/negotiation")  # creates version 2
    decide(asha, trip, approved=True, version_id=old_version, expect=409)


def test_alternatives_can_be_chosen_without_consensus(asha, trip, monkeypatch):
    monkeypatch.setattr(satisfaction, "MIN_MEMBER_SCORE", 101)
    asha("POST", f"{trip}/negotiation")
    progress = asha("GET", f"{trip}/negotiation")
    assert progress["trip_status"] == "planning"
    plans = progress["rounds"][-1]["plans"]

    itinerary = asha("POST", f"{trip}/alternatives/1")

    assert {i["activity_id"] for i in itinerary["items"]} == set(plans[1]["activity_ids"])
    asha("POST", f"{trip}/alternatives/9", expect=404)


def test_impossible_trip_explains_what_blocks_it(asha, trip):
    asha("PUT", f"{trip}/budget", {"amount": 100})
    asha("POST", f"{trip}/negotiation")

    progress = asha("GET", f"{trip}/negotiation")

    assert progress["trip_status"] == "failed"
    assert progress["rounds"][0]["blockers"] == [{"user_id": asha.id, "limit": "budget"}]


def test_ai_failure_is_shown_without_details_and_can_be_retried(client, asha, trip, llm):
    def fail(*_):
        raise LLMError("secret internal detail")

    llm.generate, original = fail, llm.generate
    asha("POST", f"{trip}/negotiation")
    progress = asha("GET", f"{trip}/negotiation")
    assert progress["trip_status"] == "failed"
    assert "Please try again" in progress["rounds"][0]["problem"]
    assert "secret" not in str(progress)
    assert "secret" not in str(asha("POST", "/me/preferences/analyze", {"text": "x"}, expect=503))

    llm.generate = original
    asha("POST", f"{trip}/negotiation")
    assert asha("GET", f"{trip}/negotiation")["trip_status"] == "awaiting_approval"


def test_trip_feedback_becomes_private_memories(asha, ravi, trip):
    asha("POST", f"{trip}/reflection", {"text": "Great"}, expect=409)  # not finalized yet
    asha("POST", f"{trip}/negotiation")
    for member in (asha, ravi):
        decide(member, trip, approved=True)

    drafts = asha("POST", f"{trip}/reflection", {"text": "Great"})
    trip_id = int(trip.split("/")[-1])
    saved = asha("POST", "/me/memories", {"contents": drafts, "trip_id": trip_id})

    assert ravi("GET", "/me/memories") == []
    group = asha("GET", "/groups")[0]["id"]
    assert ravi("GET", f"/groups/{group}/shared-memories") == []
    ravi("PATCH", f"/me/memories/{saved[0]['id']}", {"is_shared": True}, expect=404)
    asha("PATCH", f"/me/memories/{saved[0]['id']}", {"is_shared": True})
    assert ravi("GET", f"/groups/{group}/shared-memories") == [
        {"user_id": asha.id, "content": "Hampi was wonderful"}
    ]


def test_interrupted_negotiation_is_recovered_at_startup(db, asha, trip, llm):
    trip_row = db.get(Trip, int(trip.split("/")[-1]))
    trip_row.status = "negotiating"
    db.add(NegotiationRound(trip_id=trip_row.id, run_number=1, round_number=1))
    db.commit()

    assert recover_interrupted_negotiations(db) == 1

    progress = asha("GET", f"{trip}/negotiation")
    assert progress["trip_status"] == "failed"
    assert "restarted" in progress["rounds"][0]["problem"]
    asha("POST", f"{trip}/negotiation")
    assert llm.negotiator_prompts
