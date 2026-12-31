from fastapi import APIRouter, BackgroundTasks, status

from app.api.deps import DB, CurrentUser, Mail
from app.core.config import get_settings
from app.models import Group, GroupInvitation, GroupMember, Trip
from app.schemas.group import GroupCreate, GroupMemberAdd
from app.schemas.trip import TripCreate
from app.schemas.views import (
    AddedView,
    GroupView,
    InvitationView,
    MemberView,
    SharedMemoryView,
    TripView,
)
from app.services import groups, invitations, trips
from app.services.memories import list_shared_memories

router = APIRouter(prefix="/groups", tags=["groups"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=GroupView)
def create_group(db: DB, user: CurrentUser, data: GroupCreate) -> Group:
    return groups.create_group(db, user.id, data)


@router.get("", response_model=list[GroupView])
def list_groups(db: DB, user: CurrentUser) -> list[Group]:
    return groups.list_groups(db, user.id)


@router.get("/{group_id}/members")
def list_members(db: DB, user: CurrentUser, group_id: int) -> list[MemberView]:
    return [_member_view(m) for m in groups.list_members(db, group_id, user.id)]


@router.post("/{group_id}/members", status_code=status.HTTP_201_CREATED)
def add_member(
    db: DB,
    user: CurrentUser,
    group_id: int,
    data: GroupMemberAdd,
    mailer: Mail,
    background: BackgroundTasks,
) -> AddedView:
    """Adds a registered user. Anyone else gets an email with a link to join."""
    settings = get_settings()
    member = invitations.add_or_invite(db, group_id, user, data, mailer, settings)
    if member is not None and mailer is not None:
        email = invitations.added_email(member, user, settings)
        background.add_task(invitations.send_quietly, mailer, email)
    return AddedView(joined=member is not None)


@router.delete("/{group_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(db: DB, user: CurrentUser, group_id: int, user_id: int) -> None:
    """With your own ID you leave the group. The owner can remove anybody."""
    groups.remove_member(db, group_id, user.id, user_id)


@router.get("/{group_id}/invitations", response_model=list[InvitationView])
def list_invitations(db: DB, user: CurrentUser, group_id: int) -> list[GroupInvitation]:
    return invitations.list_invitations(db, group_id, user.id)


@router.delete("/{group_id}/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_invitation(db: DB, user: CurrentUser, group_id: int, invitation_id: int) -> None:
    invitations.cancel_invitation(db, group_id, user.id, invitation_id)


@router.get("/{group_id}/shared-memories")
def shared_memories(db: DB, user: CurrentUser, group_id: int) -> list[SharedMemoryView]:
    return [
        SharedMemoryView(user_id=owner_id, content=memory.content)
        for memory, owner_id in list_shared_memories(db, group_id, user.id)
    ]


@router.post("/{group_id}/trips", status_code=status.HTTP_201_CREATED, response_model=TripView)
def create_trip(db: DB, user: CurrentUser, group_id: int, data: TripCreate) -> Trip:
    return trips.create_trip(db, group_id, user.id, data)


@router.get("/{group_id}/trips", response_model=list[TripView])
def list_trips(db: DB, user: CurrentUser, group_id: int) -> list[Trip]:
    return trips.list_trips(db, group_id, user.id)


def _member_view(member: GroupMember) -> MemberView:
    return MemberView(user_id=member.user_id, name=member.user.name, role=member.role)
