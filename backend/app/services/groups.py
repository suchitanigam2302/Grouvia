"""Group creation and membership."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models import Group, GroupMember, GroupRole, User
from app.schemas.group import GroupCreate, GroupMemberAdd
from app.services.errors import ConflictError, NotFoundError, PermissionDeniedError


def create_group(db: Session, owner_id: int, data: GroupCreate) -> Group:
    """Create a group and add its creator as the owner."""
    if db.get(User, owner_id) is None:
        raise NotFoundError("User not found")
    group = Group(
        name=data.name,
        created_by=owner_id,
        members=[GroupMember(user_id=owner_id, role=GroupRole.OWNER)],
    )
    db.add(group)
    db.commit()
    return group


def add_member(db: Session, group_id: int, requester_id: int, data: GroupMemberAdd) -> GroupMember:
    """Add a registered user to a group. Only the group owner may do this."""
    if require_membership(db, group_id, requester_id).role is not GroupRole.OWNER:
        raise PermissionDeniedError("Only the group owner can add members")

    user = db.scalar(select(User).where(User.email == data.email))
    if user is None:
        raise NotFoundError("No registered user has this email")

    member = GroupMember(group_id=group_id, user_id=user.id, role=GroupRole.MEMBER)
    db.add(member)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if exc.orig.diag.constraint_name == "uq_group_members_group_id_user_id":
            raise ConflictError("This user is already in the group") from exc
        raise
    return member


def list_members(db: Session, group_id: int, requester_id: int) -> list[GroupMember]:
    """List a group's members. Only members may see the list."""
    require_membership(db, group_id, requester_id)
    query = (
        select(GroupMember)
        .where(GroupMember.group_id == group_id)
        .options(joinedload(GroupMember.user))  # one query instead of one per member
        .order_by(GroupMember.id)
    )
    return list(db.scalars(query))


def list_groups(db: Session, user_id: int) -> list[Group]:
    """List the groups a user belongs to."""
    query = select(Group).join(GroupMember).where(GroupMember.user_id == user_id).order_by(Group.id)
    return list(db.scalars(query))


def require_membership(db: Session, group_id: int, user_id: int) -> GroupMember:
    """Return the user's membership, or fail if they are not in the group."""
    membership = db.scalar(
        select(GroupMember).where(GroupMember.group_id == group_id, GroupMember.user_id == user_id)
    )
    if membership is None:
        # Same answer for "does not exist" and "not yours", so outsiders learn nothing.
        raise NotFoundError("Group not found")
    return membership
