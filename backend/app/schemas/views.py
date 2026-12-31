"""What the API returns. Separate from the database models, so nothing leaks by accident."""

from datetime import date, datetime, time
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.models.group import GroupRole
from app.models.itinerary import ApprovalStatus, VersionStatus
from app.models.negotiation import RoundStatus
from app.models.trip import TripStatus
from app.schemas.plan import Blocker, Conflict, MemberReview, ScoredPlan, SharedProposal
from app.schemas.preference import PreferenceInput


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserView(View):
    id: int
    name: str
    email: str


class TokenView(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginOptions(BaseModel):
    """What this server is set up for, so the login page shows only what works."""

    google_client_id: str | None
    password_reset: bool


class GroupView(View):
    id: int
    name: str
    created_by: int


class MemberView(BaseModel):
    """Other members see a name and role, not the email address."""

    user_id: int
    name: str
    role: GroupRole


class AddedView(BaseModel):
    """False means that the person has no account yet and received an invitation."""

    joined: bool


class InvitationView(View):
    id: int
    email: str
    sent_at: datetime


class InvitationPreview(BaseModel):
    group_name: str
    invited_by: str
    email: str


class TripView(View):
    id: int
    group_id: int
    title: str
    start_date: date
    end_date: date
    group_budget: Decimal | None
    status: TripStatus


class PreferenceView(PreferenceInput):
    id: int
    trip_id: int | None


class TripMemberView(BaseModel):
    """The group sees whether a budget is set, but not the amount."""

    user_id: int
    name: str
    role: GroupRole
    has_budget: bool
    preferences: list[PreferenceInput]
    # Hard limits that the system has no data for, such as an allergy
    check_yourself: list[str]


class MemoryView(View):
    id: int
    content: str
    is_shared: bool
    source_trip_id: int | None
    created_at: datetime


class SharedMemoryView(BaseModel):
    user_id: int
    content: str


class AgentView(BaseModel):
    user_id: int
    proposal: SharedProposal | None = None
    review: MemberReview | None = None


class RoundView(BaseModel):
    round_number: int
    status: RoundStatus
    group_score: float | None
    conflicts: list[Conflict]
    plans: list[ScoredPlan]
    blockers: list[Blocker]
    problem: str | None
    agents: list[AgentView]


class NegotiationView(BaseModel):
    trip_status: TripStatus
    run_number: int | None
    rounds: list[RoundView]


class ItineraryItemView(View):
    day_number: int
    start_time: time
    end_time: time
    activity_id: str
    estimated_cost: Decimal


class ApprovalView(View):
    user_id: int
    status: ApprovalStatus
    satisfaction_score: float
    feedback: str | None
    rejected_activities: list[str]


class ItineraryView(BaseModel):
    version_id: int
    version_number: int
    status: VersionStatus
    group_score: float
    total_cost: Decimal
    items: list[ItineraryItemView]
    approvals: list[ApprovalView]
