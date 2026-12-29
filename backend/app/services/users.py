"""User registration and login."""

from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models import AgentProfile, User
from app.schemas.user import UserCreate
from app.services.errors import ConflictError


def register_user(db: Session, data: UserCreate) -> User:
    """Create a user and their personal agent together: both are saved or neither is."""
    user = User(
        name=data.name,
        email=data.email,
        password_hash=hash_password(data.password.get_secret_value()),
        agent_profile=AgentProfile(),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # The database decides, so two simultaneous sign-ups cannot both succeed.
        if exc.orig.diag.constraint_name == "uq_users_email":
            raise ConflictError("This email is already registered") from exc
        raise
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    """Return the user if the email and password match."""
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    # Always check a hash. A faster answer for unknown emails would reveal who is registered.
    matches = verify_password(password, user.password_hash if user else _dummy_hash())
    return user if user is not None and matches else None


@lru_cache
def _dummy_hash() -> str:
    return hash_password("not a real password")
