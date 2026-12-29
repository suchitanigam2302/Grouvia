"""The record of what agents proposed in each negotiation round."""

from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, IdMixin, enum_column


class RoundStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    CONSENSUS = "consensus"
    NO_CONSENSUS = "no_consensus"
    FAILED = "failed"


class NegotiationRound(IdMixin, CreatedAtMixin, Base):
    """run_number increases each time members request changes and negotiation restarts."""

    __tablename__ = "negotiation_rounds"
    __table_args__ = (
        UniqueConstraint("trip_id", "run_number", "round_number"),
        CheckConstraint("run_number >= 1 AND round_number >= 1", name="numbers_positive"),
        CheckConstraint("group_score BETWEEN 0 AND 100", name="group_score_range"),
    )

    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"))
    run_number: Mapped[int]
    round_number: Mapped[int]
    status: Mapped[RoundStatus] = mapped_column(
        enum_column(RoundStatus, "status"),
        default=RoundStatus.IN_PROGRESS,
        server_default=RoundStatus.IN_PROGRESS.value,
    )
    conflicts: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    # Scored plans, best first. Later code reads them as one document.
    plans: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    # Filled only when no destination suits everyone
    blockers: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    problem: Mapped[str | None] = mapped_column(Text)  # a message that is safe to show
    group_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))


class AgentProposal(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "agent_proposals"
    __table_args__ = (UniqueConstraint("round_id", "agent_profile_id"),)

    round_id: Mapped[int] = mapped_column(ForeignKey("negotiation_rounds.id", ondelete="CASCADE"))
    agent_profile_id: Mapped[int] = mapped_column(
        ForeignKey("agent_profiles.id", ondelete="CASCADE"), index=True
    )
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
