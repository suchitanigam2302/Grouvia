"""Adding people to a group by email, whether or not they already have an account."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.email import Mailer
from app.core.limits import INVITATIONS
from app.core.security import create_invite_token, read_invite_token
from app.models import Group, GroupInvitation, GroupMember, GroupRole, User
from app.schemas.group import GroupMemberAdd
from app.services.errors import (
    ConflictError,
    EmailError,
    InvalidLinkError,
    NotFoundError,
    PermissionDeniedError,
)
from app.services.groups import add_member, require_membership

logger = logging.getLogger("uvicorn.error")

LINK_DAYS = 7
WAIT = timedelta(minutes=1)
# Keeps a group from being used to send emails to a long list of strangers.
MAX_OPEN = 20

INVITE_TEXT = """Hi,

{inviter} invites you to the group "{group}" on Grouvia.

Grouvia helps friends agree on one trip. You get a personal travel agent that speaks for you.

Open this link to create an account, or to log in, and join the group:

{link}

The link works for {days} days. If you do not know {inviter}, ignore this email. Nothing happens
and you have no account.
"""

ADDED_TEXT = """Hi {name},

{inviter} added you to the group "{group}" on Grouvia. You can plan trips together now:

{link}
"""


def add_or_invite(
    db: Session,
    group_id: int,
    requester: User,
    data: GroupMemberAdd,
    mailer: Mailer | None,
    settings: Settings,
) -> GroupMember | None:
    """Add a registered user, or email an invitation and return None."""
    _require_owner(db, group_id, requester.id)
    # The lock makes parallel requests of one group count and send one after the other.
    group = db.get(Group, group_id, with_for_update=True)
    invitation = db.scalar(
        select(GroupInvitation).where(
            GroupInvitation.group_id == group_id, GroupInvitation.email == data.email
        )
    )
    if db.scalar(select(User.id).where(User.email == data.email)) is not None:
        if invitation is not None:
            db.delete(invitation)  # they registered without using the link
        return add_member(db, group_id, requester.id, data)

    if mailer is None:
        raise NotFoundError("No account uses this email, and this server cannot send invitations")
    now = datetime.now(UTC)
    if invitation is None and _count_open(db, group_id) >= MAX_OPEN:
        raise ConflictError(f"A group can have {MAX_OPEN} open invitations. Cancel one first.")
    if invitation is not None and invitation.sent_at > now - WAIT:
        raise ConflictError("An invitation was just sent. Wait a minute before you send it again.")
    INVITATIONS.use(requester.id)
    if invitation is None:
        invitation = GroupInvitation(group_id=group_id, email=data.email)
        db.add(invitation)
    invitation.sent_at = now
    invitation.invited_by = requester.id
    db.flush()

    token = create_invite_token(
        invitation.id, settings.jwt_secret.get_secret_value(), timedelta(days=LINK_DAYS)
    )
    text = INVITE_TEXT.format(
        inviter=_one_line(requester.name),
        group=_one_line(group.name),
        link=f"{settings.app_url.rstrip('/')}/invite#{token}",
        days=LINK_DAYS,
    )
    try:
        # Not in the background: the owner must know when the email could not be sent.
        mailer(data.email, f"{_one_line(requester.name)} invites you to plan a trip", text)
    except OSError as exc:  # includes every smtplib error
        db.rollback()
        logger.exception("Could not send an invitation")
        raise EmailError(
            "The invitation could not be sent. Check the address and try again."
        ) from exc
    db.commit()
    return None


def added_email(member: GroupMember, inviter: User, settings: Settings) -> tuple[str, str, str]:
    """Address, subject and text of the information for a user who was added directly."""
    inviter_name, group_name = _one_line(inviter.name), _one_line(member.group.name)
    text = ADDED_TEXT.format(
        name=_one_line(member.user.name),
        inviter=inviter_name,
        group=group_name,
        link=f"{settings.app_url.rstrip('/')}/groups/{member.group_id}",
    )
    return member.user.email, f"{inviter_name} added you to {group_name}", text


def send_quietly(mailer: Mailer, email: tuple[str, str, str]) -> None:
    """For emails that are only information. The member is in the group either way."""
    try:
        mailer(*email)
    except OSError:
        logger.exception("Could not send an email")


def list_invitations(db: Session, group_id: int, requester_id: int) -> list[GroupInvitation]:
    """Only the owner sees them, because they contain email addresses."""
    _require_owner(db, group_id, requester_id)
    query = select(GroupInvitation).where(GroupInvitation.group_id == group_id)
    return list(db.scalars(query.order_by(GroupInvitation.id)))


def cancel_invitation(db: Session, group_id: int, requester_id: int, invitation_id: int) -> None:
    _require_owner(db, group_id, requester_id)
    invitation = db.get(GroupInvitation, invitation_id)
    if invitation is None or invitation.group_id != group_id:
        raise NotFoundError("Invitation not found")
    db.delete(invitation)
    db.commit()


def read_invitation(
    db: Session, token: str, settings: Settings, for_update: bool = False
) -> GroupInvitation:
    invitation_id = read_invite_token(token, settings.jwt_secret.get_secret_value())
    invitation = (
        db.get(GroupInvitation, invitation_id, with_for_update=for_update)
        if invitation_id is not None
        else None
    )
    if invitation is None:
        raise InvalidLinkError("This invitation is not valid any more. Ask for a new one.")
    return invitation


def accept_invitation(db: Session, user: User, token: str, settings: Settings) -> Group:
    """Whoever has the link may join once. The email address of the account may be different."""
    invitation = read_invitation(db, token, settings, for_update=True)
    group = invitation.group
    is_member = db.scalar(
        select(GroupMember.id).where(
            GroupMember.group_id == group.id, GroupMember.user_id == user.id
        )
    )
    if is_member is None:
        db.add(GroupMember(group_id=group.id, user_id=user.id, role=GroupRole.MEMBER))
    db.delete(invitation)
    db.commit()
    return group


def _count_open(db: Session, group_id: int) -> int:
    query = select(func.count()).select_from(GroupInvitation)
    return db.scalar(query.where(GroupInvitation.group_id == group_id))


def _require_owner(db: Session, group_id: int, user_id: int) -> None:
    if require_membership(db, group_id, user_id).role is not GroupRole.OWNER:
        raise PermissionDeniedError("Only the group owner can add members")


def _one_line(name: str) -> str:
    """Names come from users. A line break could add text or break the subject."""
    return " ".join(name.split())
