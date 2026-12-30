"""What a person can do with the link from an invitation email."""

from fastapi import APIRouter

from app.api.deps import DB, CurrentUser
from app.core.config import get_settings
from app.models import Group
from app.schemas.group import InvitationLink
from app.schemas.views import GroupView, InvitationPreview
from app.services import invitations

router = APIRouter(prefix="/invitations", tags=["invitations"])


@router.post("/preview")
def preview(db: DB, data: InvitationLink) -> InvitationPreview:
    """Works without login. POST, so the secret token does not appear in server logs."""
    invitation = invitations.read_invitation(db, data.token, get_settings())
    return InvitationPreview(
        group_name=invitation.group.name,
        invited_by=invitation.inviter.name,
        email=invitation.email,
    )


@router.post("/accept", response_model=GroupView)
def accept(db: DB, user: CurrentUser, data: InvitationLink) -> Group:
    return invitations.accept_invitation(db, user, data.token, get_settings())
