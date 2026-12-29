"""What a member wants, and what their agent remembers."""

from enum import StrEnum

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, IdMixin, enum_column

EMBEDDING_DIMENSIONS = 768


class PreferenceCategory(StrEnum):
    DESTINATION = "destination"
    ACTIVITY = "activity"
    FOOD = "food"
    PACE = "pace"
    OTHER = "other"


class Sentiment(StrEnum):
    LIKE = "like"
    DISLIKE = "dislike"


class MemberPreference(IdMixin, CreatedAtMixin, Base):
    """trip_id NULL = permanent preference. trip_id set = only for that trip."""

    __tablename__ = "member_preferences"
    __table_args__ = (
        CheckConstraint("weight BETWEEN 1 AND 5", name="weight_range"),
        # Normally SQL treats two NULLs as different, which would allow duplicate
        # permanent preferences. NULLS NOT DISTINCT closes that gap.
        UniqueConstraint(
            "user_id", "trip_id", "category", "value", postgresql_nulls_not_distinct=True
        ),
    )

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    trip_id: Mapped[int | None] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[PreferenceCategory] = mapped_column(
        enum_column(PreferenceCategory, "category")
    )
    value: Mapped[str] = mapped_column(String(200))
    sentiment: Mapped[Sentiment] = mapped_column(enum_column(Sentiment, "sentiment"))
    weight: Mapped[int] = mapped_column(SmallInteger, default=3, server_default="3")
    is_hard: Mapped[bool] = mapped_column(default=False, server_default=false())


class AgentMemory(IdMixin, CreatedAtMixin, Base):
    """One past experience. Private to its agent unless is_shared is true."""

    __tablename__ = "agent_memories"

    agent_profile_id: Mapped[int] = mapped_column(
        ForeignKey("agent_profiles.id", ondelete="CASCADE"), index=True
    )
    # SET NULL: deleting a trip must not erase what the agent learned from it.
    source_trip_id: Mapped[int | None] = mapped_column(
        ForeignKey("trips.id", ondelete="SET NULL"), index=True
    )
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    is_shared: Mapped[bool] = mapped_column(default=False, server_default=false())
