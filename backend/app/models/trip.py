"""Trips and the limits they must respect."""

from datetime import date
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, IdMixin, enum_column


class TripStatus(StrEnum):
    PLANNING = "planning"
    NEGOTIATING = "negotiating"
    AWAITING_APPROVAL = "awaiting_approval"
    FINALIZED = "finalized"
    FAILED = "failed"


class ConstraintType(StrEnum):
    BUDGET = "budget"
    DIETARY = "dietary"
    ACCESSIBILITY = "accessibility"
    AVOID = "avoid"
    OTHER = "other"


class Trip(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "trips"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="dates_in_order"),
        CheckConstraint("group_budget > 0", name="group_budget_positive"),
    )

    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(150))
    start_date: Mapped[date]
    end_date: Mapped[date]
    # Numeric, not float: floats cannot store many decimal amounts exactly.
    group_budget: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    status: Mapped[TripStatus] = mapped_column(
        enum_column(TripStatus, "status"),
        default=TripStatus.PLANNING,
        server_default=TripStatus.PLANNING.value,
    )


class TripConstraint(IdMixin, CreatedAtMixin, Base):
    """A hard limit for one trip. user_id is NULL when it applies to the whole group."""

    __tablename__ = "trip_constraints"
    __table_args__ = (
        CheckConstraint(
            "type <> 'budget' OR "
            "(user_id IS NOT NULL AND numeric_value IS NOT NULL AND numeric_value > 0)",
            name="budget_is_complete",
        ),
        CheckConstraint("type = 'budget' OR text_value IS NOT NULL", name="text_is_present"),
        # Partial unique index: each member has at most one budget per trip.
        Index(
            "uq_trip_constraints_one_budget",
            "trip_id",
            "user_id",
            unique=True,
            postgresql_where=text("type = 'budget'"),
        ),
    )

    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[ConstraintType] = mapped_column(enum_column(ConstraintType, "type"))
    numeric_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    text_value: Mapped[str | None] = mapped_column(Text)
