"""Password hashing and login tokens."""

from datetime import UTC, datetime, timedelta
from typing import NamedTuple

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

ALGORITHM = "HS256"
# Mark what a link is for, so a link is never accepted as a login or the other way round.
RESET = "password-reset"
INVITE = "group-invitation"
# The values that OWASP recommends for small servers. The library default takes 5 seconds on a free
# server with a tenth of a CPU. Older hashes contain their own values and still work.
_hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)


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


def create_invite_token(invitation_id: int, secret: str, lifetime: timedelta) -> str:
    return _create({"sub": str(invitation_id), "aud": INVITE}, secret, lifetime)


def read_invite_token(token: str, secret: str) -> int | None:
    found = _read(token, secret, audience=INVITE)
    return found.user_id if found else None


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
