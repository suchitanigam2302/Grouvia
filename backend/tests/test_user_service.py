import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.core.security import hash_password, verify_password
from app.models import AgentProfile, User
from app.schemas.user import UserCreate
from app.services.errors import ConflictError
from app.services.users import register_user


def user_data(**changes) -> UserCreate:
    values = {"name": "Asha", "email": "asha@example.com", "password": "password123"}
    return UserCreate(**(values | changes))


def test_password_hash_verifies_only_the_right_password():
    hashed = hash_password("password123")

    assert "password123" not in hashed
    assert verify_password("password123", hashed)
    assert not verify_password("wrong-password", hashed)


@pytest.mark.parametrize(
    "bad_value", [{"name": "   "}, {"email": "not-an-email"}, {"password": "short"}]
)
def test_invalid_input_is_rejected(bad_value):
    with pytest.raises(ValidationError):
        user_data(**bad_value)


@pytest.mark.integration
def test_registration_creates_user_and_agent(db):
    user = register_user(db, user_data(email="Asha@Example.com"))

    assert user.email == "asha@example.com"
    assert user.password_hash != "password123"
    assert user.agent_profile.id is not None


@pytest.mark.integration
def test_duplicate_email_is_rejected_and_leaves_no_extra_agent(db):
    register_user(db, user_data())

    with pytest.raises(ConflictError):
        register_user(db, user_data(email="ASHA@example.com"))

    assert db.scalar(select(func.count()).select_from(User)) == 1
    assert db.scalar(select(func.count()).select_from(AgentProfile)) == 1
