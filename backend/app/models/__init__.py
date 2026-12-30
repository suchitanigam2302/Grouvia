"""Import every model so SQLAlchemy and Alembic know about all tables."""

from app.models.base import Base
from app.models.group import Group, GroupInvitation, GroupMember, GroupRole
from app.models.itinerary import ItineraryApproval, ItineraryItem, ItineraryVersion
from app.models.negotiation import AgentProposal, NegotiationRound
from app.models.preference import AgentMemory, MemberPreference
from app.models.trip import Trip, TripConstraint
from app.models.user import AgentProfile, User

__all__ = [
    "AgentMemory",
    "AgentProfile",
    "AgentProposal",
    "Base",
    "Group",
    "GroupInvitation",
    "GroupMember",
    "GroupRole",
    "ItineraryApproval",
    "ItineraryItem",
    "ItineraryVersion",
    "MemberPreference",
    "NegotiationRound",
    "Trip",
    "TripConstraint",
    "User",
]
