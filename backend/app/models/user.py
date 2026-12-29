"""Users and their personal agents."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin

if TYPE_CHECKING:
    from app.models.group import GroupMember


class User(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lowercase"),)

    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))

    agent_profile: Mapped[AgentProfile] = relationship(back_populates="user")
    memberships: Mapped[list[GroupMember]] = relationship(back_populates="user")


class AgentProfile(IdMixin, CreatedAtMixin, Base):
    """The persistent identity of one user's Personal Travel Agent."""

    __tablename__ = "agent_profiles"

    # unique=True makes this one-to-one: one user, one agent.
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    travel_style: Mapped[str | None] = mapped_column(String(50))
    summary: Mapped[str | None] = mapped_column(Text)

    user: Mapped[User] = relationship(back_populates="agent_profile")
