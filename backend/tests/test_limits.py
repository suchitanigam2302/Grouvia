import pytest

from app.core import limits
from app.core.email import get_mailer
from app.core.limits import Limit, TooManyRequestsError
from app.main import app
from tests.test_api import Member
from tests.test_api import client as client  # noqa: F401  (fixture)
from tests.test_api import llm as llm  # noqa: F401  (fixture)


def test_limit_counts_each_key_alone_and_forgets_old_actions(monkeypatch):
    now = 0.0
    monkeypatch.setattr("app.core.limits.time.monotonic", lambda: now)
    limit = Limit(2, 1, "Wait")
    limit.use("asha")
    limit.use("asha")
    limit.use("ravi")
    with pytest.raises(TooManyRequestsError, match="Wait"):
        limit.use("asha")

    now = 61.0
    limit.use("asha")


@pytest.mark.integration
def test_guessing_a_password_is_stopped_for_known_and_unknown_emails(client):
    asha = Member(client, "asha")
    for email in (asha.email, "nobody@example.com"):
        form = {"username": email.upper(), "password": "wrong"}
        codes = [client.post("/auth/login", data=form).status_code for _ in range(11)]
        assert codes == [401] * 10 + [429]

    # The right password does not help while the account is protected.
    form = {"username": asha.email, "password": "password123"}
    assert client.post("/auth/login", data=form).status_code == 429


@pytest.mark.integration
def test_ai_registration_and_invitations_are_limited(client, monkeypatch):
    asha, ravi = Member(client, "asha"), Member(client, "ravi")
    app.dependency_overrides[get_mailer] = lambda: lambda *_email: None
    group = asha("POST", "/groups", {"name": "Friends"})["id"]
    for limit in limits.ALL:
        limit.clear()
        monkeypatch.setattr(limit, "count", 1)

    for number, expect in enumerate((None, 429)):
        data = {"email": f"friend{number}@example.com"}
        asha("POST", f"/groups/{group}/members", data, expect=expect)
        asha("POST", "/me/preferences/analyze", {"text": "I love nature"}, expect=expect)
    ravi("POST", "/me/preferences/analyze", {"text": "I love nature"})  # has their own count

    data = {"name": "New", "password": "password123"}
    codes = [
        client.post("/auth/register", json=data | {"email": f"{n}@example.com"}).status_code
        for n in range(2)
    ]
    assert codes == [201, 429]
