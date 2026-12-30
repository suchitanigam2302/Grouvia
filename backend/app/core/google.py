"""Checks the signed ID token that the browser receives from Google."""

from dataclasses import dataclass
from functools import lru_cache

import jwt

KEYS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ["https://accounts.google.com", "accounts.google.com"]


class GoogleUnavailableError(Exception):
    """Google's public keys could not be loaded."""


@dataclass(frozen=True)
class GoogleAccount:
    id: str  # stays the same when the person changes their email address
    email: str
    name: str
    # Google runs this mailbox, so the person owns it today and not only when they signed up.
    owns_mailbox: bool


@lru_cache
def get_google_keys() -> jwt.PyJWKClient:
    """Google's public keys, kept in memory. Tests replace this with their own key."""
    return jwt.PyJWKClient(KEYS_URL, timeout=5)


def read_google_token(token: str, client_id: str, keys: jwt.PyJWKClient) -> GoogleAccount | None:
    """Return the account, or None if the token is not a valid one for this app."""
    try:
        claims = jwt.decode(
            token,
            keys.get_signing_key_from_jwt(token).key,
            algorithms=["RS256"],
            # Without this check, a token that somebody gave to another website would work here.
            audience=client_id,
            issuer=ISSUERS,
            leeway=30,
            options={"require": ["exp", "aud", "iss", "sub"]},
        )
    except jwt.PyJWKClientConnectionError as exc:
        raise GoogleUnavailableError from exc
    except jwt.PyJWTError:
        return None
    email = str(claims.get("email", "")).lower()
    if not email or claims.get("email_verified") is not True:
        return None
    name = str(claims.get("name") or "").strip() or email.split("@")[0]
    return GoogleAccount(
        id=claims["sub"],
        email=email,
        name=name[:100],
        owns_mailbox=email.endswith("@gmail.com") or bool(claims.get("hd")),
    )
