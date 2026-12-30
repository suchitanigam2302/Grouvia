from datetime import timedelta

import jwt
import pytest

from app.core.security import (
    create_access_token,
    create_reset_token,
    read_access_token,
    read_reset_token,
)

SECRET = "s" * 40
HOUR = timedelta(hours=1)


def test_token_returns_its_owner():
    assert read_access_token(create_access_token(7, 2, SECRET, HOUR), SECRET) == (7, 2)
    assert read_reset_token(create_reset_token(7, 2, SECRET, HOUR), SECRET) == (7, 2)


def test_reset_link_is_not_a_login_and_a_login_is_not_a_reset_link():
    assert read_access_token(create_reset_token(7, 0, SECRET, HOUR), SECRET) is None
    assert read_reset_token(create_access_token(7, 0, SECRET, HOUR), SECRET) is None


@pytest.mark.parametrize(
    "token",
    [
        create_access_token(7, 0, "another-secret-of-enough-length-123", HOUR),
        create_access_token(7, 0, SECRET, -HOUR),  # expired
        jwt.encode({"sub": "7"}, SECRET, algorithm="HS256"),  # never expires
        jwt.encode({"sub": "7", "exp": 9999999999}, None, algorithm="none"),  # not signed
        jwt.encode({"sub": "admin", "exp": 9999999999}, SECRET, algorithm="HS256"),
        "garbage",
        "",
    ],
    ids=["wrong-secret", "expired", "no-expiry", "unsigned", "bad-subject", "garbage", "empty"],
)
def test_invalid_tokens_are_rejected(token):
    assert read_access_token(token, SECRET) is None
