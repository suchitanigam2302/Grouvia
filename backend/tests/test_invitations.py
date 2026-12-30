"""Adding friends by email over HTTP. The email server is a fake."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app.core.config import get_settings
from app.core.email import get_mailer
from app.core.security import create_access_token, create_invite_token
from app.main import app
from app.models import GroupInvitation
from tests.test_api import Member
from tests.test_api import client as client  # noqa: F401  (fixture)
from tests.test_api import llm as llm  # noqa: F401  (fixture)

pytestmark = pytest.mark.integration

FRIEND = "zoya@example.com"


@pytest.fixture
def emails(client):
    sent = []
    app.dependency_overrides[get_mailer] = lambda: lambda *email: sent.append(email)
    return sent


@pytest.fixture
def asha(client):
    return Member(client, "asha")


@pytest.fixture
def group(asha):
    return f"/groups/{asha('POST', '/groups', {'name': 'Goa friends'})['id']}"


def invite(member, group, email=FRIEND, expect=None):
    return member("POST", f"{group}/members", {"email": email}, expect=expect)


def token_in(email):
    return email[2].split("/invite#")[1].split()[0]


def names(member, group):
    return [m["name"] for m in member("GET", f"{group}/members")]


def test_friend_without_an_account_gets_an_email_and_joins_with_the_link(
    client, asha, group, emails
):
    assert invite(asha, group) == {"joined": False}
    [(address, subject, text)] = emails
    assert address == FRIEND
    assert subject == "asha invites you to plan a trip"
    assert "Goa friends" in text
    assert names(asha, group) == ["asha"]  # nobody joins without agreeing

    link = {"token": token_in(emails[0])}
    preview = client.post("/invitations/preview", json=link).json()
    assert preview == {"group_name": "Goa friends", "invited_by": "asha", "email": FRIEND}

    zoya = Member(client, "zoya")
    assert zoya("GET", "/groups") == []  # an unproven email address alone gives no access
    zoya("POST", "/invitations/accept", link)
    assert names(zoya, group) == ["asha", "zoya"]
    assert asha("GET", f"{group}/invitations") == []


def test_a_link_works_once(client, asha, group, emails):
    invite(asha, group)
    link = {"token": token_in(emails[0])}
    Member(client, "zoya")("POST", "/invitations/accept", link)

    Member(client, "ravi")("POST", "/invitations/accept", link, expect=400)


def test_registered_friend_is_added_directly_and_informed(client, asha, group, emails):
    ravi = Member(client, "ravi")

    assert invite(asha, group, ravi.email) == {"joined": True}
    assert names(ravi, group) == ["asha", "ravi"]
    [(address, subject, _text)] = emails
    assert (address, subject) == (ravi.email, "asha added you to Goa friends")


def test_adding_a_friend_who_registered_meanwhile_closes_the_invitation(
    client, asha, group, emails
):
    invite(asha, group)
    zoya = Member(client, "zoya")

    assert invite(asha, group) == {"joined": True}
    assert asha("GET", f"{group}/invitations") == []
    zoya("POST", "/invitations/accept", {"token": token_in(emails[0])}, expect=400)


def test_only_the_owner_can_invite_see_and_cancel(client, asha, group, emails):
    ravi, outsider = Member(client, "ravi"), Member(client, "outsider")
    invite(asha, group, ravi.email)
    invite(asha, group)
    [invitation] = asha("GET", f"{group}/invitations")
    path = f"{group}/invitations/{invitation['id']}"

    for member, code in ((ravi, 403), (outsider, 404)):
        invite(member, group, "other@example.com", expect=code)
        member("GET", f"{group}/invitations", expect=code)
        member("DELETE", path, expect=code)

    asha("DELETE", path)
    assert (
        client.post("/invitations/preview", json={"token": token_in(emails[-1])}).status_code == 400
    )


def test_an_owner_cannot_cancel_invitations_of_another_group(client, asha, group, emails):
    invite(asha, group)
    [invitation] = asha("GET", f"{group}/invitations")
    ravi = Member(client, "ravi")
    other = f"/groups/{ravi('POST', '/groups', {'name': 'Other'})['id']}"

    ravi("DELETE", f"{other}/invitations/{invitation['id']}", expect=404)


def test_an_invitation_can_be_sent_again_after_a_minute(db, asha, group, emails):
    invite(asha, group)
    invite(asha, group, expect=409)
    db.execute(update(GroupInvitation).values(sent_at=func.now() - timedelta(minutes=2)))
    db.expire_all()
    invite(asha, group)

    assert len(emails) == 2
    assert len(asha("GET", f"{group}/invitations")) == 1


def test_open_invitations_are_limited(asha, group, emails, monkeypatch):
    monkeypatch.setattr("app.services.invitations.MAX_OPEN", 1)
    invite(asha, group)

    invite(asha, group, "second@example.com", expect=409)
    assert len(emails) == 1


def test_a_failed_email_leaves_no_invitation(db, asha, group, emails):
    def broken(*_email):
        raise ConnectionRefusedError

    app.dependency_overrides[get_mailer] = lambda: broken
    invite(asha, group, expect=503)

    assert db.scalar(select(func.count()).select_from(GroupInvitation)) == 0


def test_without_an_email_server_the_owner_is_told(asha, group):
    invite(asha, group, expect=404)


def test_expired_links_and_other_tokens_are_rejected(client, db, asha, group, emails):
    invite(asha, group)
    secret = get_settings().jwt_secret.get_secret_value()
    invitation_id = db.scalar(select(GroupInvitation.id))

    for token in (
        create_invite_token(invitation_id, secret, -timedelta(days=1)),
        create_access_token(invitation_id, 0, secret, timedelta(days=1)),
        "garbage",
    ):
        asha("POST", "/invitations/accept", {"token": token}, expect=400)


def test_line_breaks_in_names_cannot_change_the_email(client, asha, emails):
    created = asha("POST", "/groups", {"name": "Goa\nBcc: x@example.com"})
    ravi = Member(client, "ravi")
    invite(asha, f"/groups/{created['id']}", ravi.email)

    assert "\n" not in emails[0][1]
