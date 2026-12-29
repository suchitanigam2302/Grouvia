from datetime import timedelta

import jwt
import pytest

from app.core.security import create_access_token, read_access_token

SECRET = "s" * 40
HOUR = timedelta(hours=1)


def test_token_returns_the_user_id():
    assert read_access_token(create_access_token(7, SECRET, HOUR), SECRET) == 7


@pytest.mark.parametrize(
    "token",
    [
        create_access_token(7, "another-secret-of-enough-length-123", HOUR),
        create_access_token(7, SECRET, -HOUR),  # expired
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
