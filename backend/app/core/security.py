"""Password hashing and login tokens."""

from datetime import UTC, datetime, timedelta
from typing import NamedTuple

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

ALGORITHM = "HS256"
# Marks reset links, so a link is never accepted as a login or the other way round.
RESET = "password-reset"
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


class TokenOwner(NamedTuple):
    user_id: int
    version: int  # must equal User.session_version, which changes with the password


def create_access_token(user_id: int, version: int, secret: str, lifetime: timedelta) -> str:
    """A signed token. Anyone can read its content, but only the server can create it."""
    return _create({"sub": str(user_id), "ver": version}, secret, lifetime)


def read_access_token(token: str, secret: str) -> TokenOwner | None:
    """Return the owner, or None if the token is changed, expired or malformed."""
    return _read(token, secret, audience=None)


def create_reset_token(user_id: int, version: int, secret: str, lifetime: timedelta) -> str:
    """The secret part of a reset link. It stops working when the version changes."""
    return _create({"sub": str(user_id), "ver": version, "aud": RESET}, secret, lifetime)


def read_reset_token(token: str, secret: str) -> TokenOwner | None:
    return _read(token, secret, audience=RESET)


def _create(claims: dict, secret: str, lifetime: timedelta) -> str:
    now = datetime.now(UTC)
    return jwt.encode(claims | {"iat": now, "exp": now + lifetime}, secret, algorithm=ALGORITHM)


def _read(token: str, secret: str, audience: str | None) -> TokenOwner | None:
    try:
        # Naming the algorithm stops attackers from choosing a weaker one, such as "none".
        # PyJWT rejects a token whose audience is missing, different or not expected.
        payload = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],
            audience=audience,
            options={"require": ["exp", "sub"]},
        )
        return TokenOwner(int(payload["sub"]), int(payload.get("ver", 0)))
    except (jwt.InvalidTokenError, ValueError, TypeError):
        return None
