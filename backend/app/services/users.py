"""User registration and login."""

from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.google import GoogleAccount
from app.core.security import hash_password, verify_password
from app.models import AgentProfile, User
from app.schemas.user import UserCreate
from app.services.errors import ConflictError, PermissionDeniedError, WrongPasswordError


def register_user(db: Session, data: UserCreate) -> User:
    """Create a user and their personal agent together: both are saved or neither is."""
    user = User(
        name=data.name,
        email=data.email,
        password_hash=hash_password(data.password.get_secret_value()),
        agent_profile=AgentProfile(),
    )
    return _save_new(db, user)


def log_in_with_google(db: Session, account: GoogleAccount, password: str | None) -> User:
    """Find, connect or create the user of a Google account that was already checked."""
    user = db.scalar(select(User).where(User.google_id == account.id))
    if user is not None:
        return user
    user = db.scalar(select(User).where(User.email == account.email).with_for_update())
    if user is None:
        return _save_new(
            db,
            User(
                name=account.name,
                email=account.email,
                google_id=account.id,
                email_verified=True,
                agent_profile=AgentProfile(),
            ),
        )
    if user.google_id is not None:
        raise PermissionDeniedError("This email is connected to a different Google account")
    # Registration does not check the email. Somebody else may have used this address with their
    # own password, so connect only when the account certainly belongs to the same person.
    if not (user.email_verified and account.owns_mailbox):
        if password is None:
            raise ConflictError(
                "You already have an account with this email. "
                "Enter its password once to connect Google."
            )
        if not verify_password(password, user.password_hash):
            raise WrongPasswordError("Wrong password")
    user.google_id = account.id
    db.commit()
    return user


def _save_new(db: Session, user: User) -> User:
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # The database decides, so two simultaneous sign-ups cannot both succeed.
        if exc.orig.diag.constraint_name in ("uq_users_email", "uq_users_google_id"):
            raise ConflictError("This email is already registered") from exc
        raise
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    """Return the user if the email and password match."""
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    # Always check a hash. A faster answer for unknown emails would reveal who is registered.
    matches = verify_password(password, (user and user.password_hash) or _dummy_hash())
    return user if user is not None and user.password_hash and matches else None


@lru_cache
def _dummy_hash() -> str:
    return hash_password("not a real password")
