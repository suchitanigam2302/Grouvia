"""Travel groups and their members."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, IdMixin, enum_column

if TYPE_CHECKING:
    from app.models.user import User


class GroupRole(StrEnum):
    OWNER = "owner"
    MEMBER = "member"


class Group(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "groups"

    name: Mapped[str] = mapped_column(String(100))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    members: Mapped[list[GroupMember]] = relationship(back_populates="group")


class GroupMember(IdMixin, CreatedAtMixin, Base):
    """Links users and groups: a user can join many groups, a group has many users."""

    __tablename__ = "group_members"
    __table_args__ = (UniqueConstraint("group_id", "user_id"),)

    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[GroupRole] = mapped_column(enum_column(GroupRole, "role"))

    group: Mapped[Group] = relationship(back_populates="members")
    user: Mapped[User] = relationship(back_populates="memberships")


class GroupInvitation(IdMixin, CreatedAtMixin, Base):
    """An email that was sent to somebody without an account. Deleted when they join."""

    __tablename__ = "group_invitations"
    __table_args__ = (UniqueConstraint("group_id", "email"),)

    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(320))
    invited_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    group: Mapped[Group] = relationship()
    inviter: Mapped[User] = relationship()
