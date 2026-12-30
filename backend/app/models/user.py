"""Users and their personal agents."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin

if TYPE_CHECKING:
    from app.models.group import GroupMember


class User(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint("password_hash IS NOT NULL OR google_id IS NOT NULL", name="can_log_in"),
    )

    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(320), unique=True)
    # Empty for members who only log in with Google
    password_hash: Mapped[str | None] = mapped_column(String(255))
    google_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    # True once Google or a reset link proved that the member owns the email address
    email_verified: Mapped[bool] = mapped_column(server_default=text("false"))
    # Part of every login token. Raising it ends all logins of this member.
    session_version: Mapped[int] = mapped_column(server_default=text("0"))
    reset_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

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
