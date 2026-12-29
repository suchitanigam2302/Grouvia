"""Itinerary versions, their daily items, and member approvals."""

from datetime import time
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, IdMixin, enum_column


class VersionStatus(StrEnum):
    PROPOSED = "proposed"
    SUPERSEDED = "superseded"
    APPROVED = "approved"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"


class ItineraryVersion(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "itinerary_versions"
    __table_args__ = (
        UniqueConstraint("trip_id", "version_number"),
        CheckConstraint("version_number >= 1", name="version_number_positive"),
        CheckConstraint("group_score BETWEEN 0 AND 100", name="group_score_range"),
        CheckConstraint("total_cost >= 0", name="total_cost_not_negative"),
    )

    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"))
    version_number: Mapped[int]
    status: Mapped[VersionStatus] = mapped_column(
        enum_column(VersionStatus, "status"),
        default=VersionStatus.PROPOSED,
        server_default=VersionStatus.PROPOSED.value,
    )
    group_score: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    total_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class ItineraryItem(IdMixin, Base):
    __tablename__ = "itinerary_items"
    __table_args__ = (
        CheckConstraint("day_number >= 1", name="day_number_positive"),
        CheckConstraint("end_time > start_time", name="times_in_order"),
        CheckConstraint("estimated_cost >= 0", name="estimated_cost_not_negative"),
    )

    version_id: Mapped[int] = mapped_column(
        ForeignKey("itinerary_versions.id", ondelete="CASCADE"), index=True
    )
    day_number: Mapped[int]
    start_time: Mapped[time]
    end_time: Mapped[time]
    # ID from the catalogue file, so there is no foreign key. Code validates it.
    activity_id: Mapped[str] = mapped_column(String(100))
    estimated_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class ItineraryApproval(IdMixin, CreatedAtMixin, Base):
    """One member's decision about one version, with their score for that version."""

    __tablename__ = "itinerary_approvals"
    __table_args__ = (
        UniqueConstraint("version_id", "user_id"),
        CheckConstraint("satisfaction_score BETWEEN 0 AND 100", name="satisfaction_range"),
    )

    version_id: Mapped[int] = mapped_column(ForeignKey("itinerary_versions.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[ApprovalStatus] = mapped_column(
        enum_column(ApprovalStatus, "status"),
        default=ApprovalStatus.PENDING,
        server_default=ApprovalStatus.PENDING.value,
    )
    feedback: Mapped[str | None] = mapped_column(Text)
    # Catalogue IDs that this member wants removed
    rejected_activities: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    satisfaction_score: Mapped[Decimal] = mapped_column(Numeric(5, 2))
