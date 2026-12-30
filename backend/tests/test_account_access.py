"""Google login and forgotten passwords over HTTP. Google and email are fakes."""

import time
from contextlib import nullcontext
from datetime import timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.api.deps import get_session_factory
from app.core.config import get_settings
from app.core.email import get_mailer
from app.core.google import get_google_keys
from app.core.security import create_reset_token
from app.db.session import get_db
from app.main import app
from app.models import User
from tests.helpers import FakeGoogle

pytestmark = pytest.mark.integration

GMAIL = "asha@gmail.com"
OLD, NEW = "password123", "new-password-456"


@pytest.fixture(scope="module")
def google():
    return FakeGoogle()


@pytest.fixture
def emails():
    return []


@pytest.fixture
def client(db, google, emails, monkeypatch):
    monkeypatch.setattr(get_settings(), "google_client_id", google.CLIENT_ID)
    monkeypatch.setattr(get_settings(), "app_url", "https://travel.example/")
    app.dependency_overrides |= {
        get_db: lambda: db,
        get_session_factory: lambda: lambda: nullcontext(db),
        get_google_keys: lambda: google,
        get_mailer: lambda: lambda *email: emails.append(email),
    }
    yield TestClient(app)
    app.dependency_overrides.clear()


def register(client, email=GMAIL):
    data = {"name": "Asha", "email": email, "password": OLD}
    return client.post("/auth/register", json=data).json()["id"]


def login(client, password, email=GMAIL):
    return client.post("/auth/login", data={"username": email, "password": password})


def google_login(client, credential, **more):
    return client.post("/auth/google", json={"credential": credential, **more})


def me(client, response):
    token = response.json()["access_token"]
    return client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})


def ask_for_link(client, emails, email=GMAIL):
    assert client.post("/auth/forgot-password", json={"email": email}).status_code == 202
    return emails[-1][2].split("/reset-password#")[1].split()[0]


def reset(client, token, password=NEW):
    return client.post("/auth/reset-password", json={"token": token, "password": password})


# Google


def test_first_google_login_creates_a_user_with_an_agent_and_the_next_one_finds_it(
    db, client, google
):
    first = me(client, google_login(client, google.token("Asha@gmail.com"))).json()
    # The person changed their address at Google. The account ID stays the same.
    changed = google.token("new@gmail.com", sub="google-Asha@gmail.com")
    second = me(client, google_login(client, changed)).json()

    assert first == second == {"id": first["id"], "name": "Asha G", "email": GMAIL}
    assert db.get(User, first["id"]).agent_profile is not None
    assert login(client, "anything").status_code == 401  # there is no password to guess


@pytest.mark.parametrize(
    "changes",
    [
        {"aud": "another-website.apps.googleusercontent.com"},
        {"iss": "https://evil.example"},
        {"exp": time.time() - 3600},
        {"email_verified": False},
        {"key": rsa.generate_private_key(public_exponent=65537, key_size=2048)},
    ],
    ids=["other-website", "other-issuer", "expired", "email-not-verified", "wrong-signature"],
)
def test_bad_google_tokens_are_rejected(db, client, google, changes):
    assert google_login(client, google.token(GMAIL, **changes)).status_code == 401
    assert db.scalar(select(func.count()).select_from(User)) == 0


def test_text_that_is_not_a_token_is_rejected(client):
    assert google_login(client, "garbage").status_code == 401


def test_google_connects_to_a_password_account_only_with_its_password(client, google):
    """Otherwise a stranger could register your email first and later share your account."""
    user_id = register(client)
    token = google.token(GMAIL)

    assert google_login(client, token).status_code == 409
    assert google_login(client, token, password="wrong").status_code == 401
    assert me(client, google_login(client, token, password=OLD)).json()["id"] == user_id
    assert google_login(client, token).is_success  # asked only once
    assert login(client, OLD).is_success  # both ways work


def test_after_a_reset_the_email_is_proven_so_google_connects_directly(client, google, emails):
    user_id = register(client)
    reset(client, ask_for_link(client, emails))

    assert me(client, google_login(client, google.token(GMAIL))).json()["id"] == user_id


def test_a_mailbox_outside_google_still_needs_the_password(client, google, emails):
    email = "asha@company.example"
    register(client, email)
    reset(client, ask_for_link(client, emails, email))

    assert google_login(client, google.token(email)).status_code == 409


def test_an_email_cannot_be_connected_to_a_second_google_account(client, google):
    google_login(client, google.token(GMAIL))

    assert google_login(client, google.token(GMAIL, sub="somebody-else")).status_code == 403


def test_google_being_down_is_not_reported_as_a_wrong_login(client, google, monkeypatch):
    def fail(_token):
        raise jwt.PyJWKClientConnectionError("no network")

    monkeypatch.setattr(google, "get_signing_key_from_jwt", fail)

    assert google_login(client, "any").status_code == 503


# Forgotten password


def test_reset_link_sets_a_new_password_once_and_ends_old_logins(client, emails):
    register(client)
    old_login = login(client, OLD)
    link = ask_for_link(client, emails, "ASHA@gmail.com")

    assert emails[0][0] == GMAIL
    assert "https://travel.example/reset-password#" in emails[0][2]
    assert reset(client, link).status_code == 204
    assert reset(client, link, "another-password").status_code == 400
    assert me(client, old_login).status_code == 401
    assert login(client, OLD).status_code == 401
    assert me(client, login(client, NEW)).is_success


def test_unknown_email_gets_the_same_answer_but_no_email(client, emails):
    register(client)
    known = client.post("/auth/forgot-password", json={"email": GMAIL})
    unknown = client.post("/auth/forgot-password", json={"email": "nobody@example.com"})

    assert (known.status_code, known.content) == (unknown.status_code, unknown.content)
    assert [to for to, *_ in emails] == [GMAIL]


def test_only_one_email_per_minute(db, client, emails):
    register(client)
    for _ in range(3):
        ask_for_link(client, emails)
    assert len(emails) == 1

    db.execute(update(User).values(reset_requested_at=func.now() - timedelta(minutes=2)))
    ask_for_link(client, emails)
    assert len(emails) == 2


def test_expired_and_invalid_links_and_short_passwords_are_rejected(client, emails):
    user_id = register(client)
    secret = get_settings().jwt_secret.get_secret_value()

    assert reset(client, create_reset_token(user_id, 0, secret, -timedelta(1))).status_code == 400
    assert reset(client, login(client, OLD).json()["access_token"]).status_code == 400
    assert reset(client, "garbage").status_code == 400
    assert reset(client, ask_for_link(client, emails), "short").status_code == 422
    assert login(client, OLD).is_success


def test_a_broken_email_server_does_not_break_the_page(client):
    register(client)

    def broken(*_email):
        raise ConnectionRefusedError

    app.dependency_overrides[get_mailer] = lambda: broken
    assert client.post("/auth/forgot-password", json={"email": GMAIL}).status_code == 202


# Not set up


def test_a_server_without_google_and_email_says_so(client, google, monkeypatch):
    ready = client.get("/auth/options").json()
    assert ready == {"google_client_id": google.CLIENT_ID, "password_reset": True}

    monkeypatch.setattr(get_settings(), "google_client_id", None)
    app.dependency_overrides[get_mailer] = lambda: None

    assert client.get("/auth/options").json() == {"google_client_id": None, "password_reset": False}
    assert google_login(client, google.token(GMAIL)).status_code == 503
    assert client.post("/auth/forgot-password", json={"email": GMAIL}).status_code == 503
