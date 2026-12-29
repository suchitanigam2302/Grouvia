"""User registration."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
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
