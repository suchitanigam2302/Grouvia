"""Forgotten passwords: an email with a link that works once and for a short time."""

import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import timedelta

from sqlalchemy import func, or_, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.email import Mailer
from app.core.security import create_reset_token, hash_password, read_reset_token
from app.models import User
from app.services.errors import InvalidLinkError

logger = logging.getLogger("uvicorn.error")

LINK_MINUTES = 30
# Nobody can fill a member's inbox by asking again and again.
WAIT = timedelta(minutes=1)

EMAIL_TEXT = """Hi {name},

Somebody asked for a new password for your TravelSync AI account. Open this link to choose one:

{link}

The link works once, for {minutes} minutes. If it was not you, ignore this email. Your password
stays the same.
"""


def send_reset_link(
    sessions: Callable[[], AbstractContextManager[Session]],
    mailer: Mailer,
    settings: Settings,
    email: str,
) -> None:
    """Runs in the background, so the answer never shows whether the email is registered."""
    with sessions() as db:
        # One statement checks and saves the time, so parallel requests send one email.
        user = db.scalar(
            update(User)
            .where(
                User.email == email,
                or_(
                    User.reset_requested_at.is_(None),
                    User.reset_requested_at < func.now() - WAIT,
                ),
            )
            .values(reset_requested_at=func.now())
            .returning(User)
        )
        db.commit()
        if user is None:
            return
        token = create_reset_token(
            user.id,
            user.session_version,
            settings.jwt_secret.get_secret_value(),
            timedelta(minutes=LINK_MINUTES),
        )
        # The part after # stays in the browser. It never reaches server logs.
        link = f"{settings.app_url.rstrip('/')}/reset-password#{token}"
        text = EMAIL_TEXT.format(name=user.name, link=link, minutes=LINK_MINUTES)
        address = user.email
    try:
        mailer(address, "Choose a new TravelSync AI password", text)
    except OSError:  # includes every smtplib error
        logger.exception("Could not send a password reset email")


def reset_password(db: Session, token: str, password: str, secret: str) -> None:
    found = read_reset_token(token, secret)
    # The lock makes a second use of the same link wait, and then fail.
    user = db.get(User, found.user_id, with_for_update=True) if found else None
    if user is None or user.session_version != found.version:
        db.rollback()
        raise InvalidLinkError("This link is not valid any more. Ask for a new one.")
    user.password_hash = hash_password(password)
    user.email_verified = True  # only the owner of the mailbox has the link
    # Cancels this link, other links and every login, also one of a thief.
    user.session_version += 1
    db.commit()
